"""Delegated staff management, separate from public candidate/recruiter accounts."""

import secrets
from types import MethodType

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Group, Permission, User
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_GET, require_http_methods

from .account_recovery import recovery_quarantined
from .account_security import AccountEmailDeliveryError, _send_account_email
from .models import (
    AccountActionToken,
    CandidateProfile,
    DeletedAccountTombstone,
    DeletionRequest,
    StaffMembership,
    UserRole,
)
from .staff_sections import ALL_PERMISSIONS, SECTION_LABELS, SECTION_PERMISSIONS

ROLE_GROUPS = {"admin": "ENTER Workspace Admin", "member": "ENTER Workspace Member"}

WORKSPACE_PERMISSIONS = ALL_PERMISSIONS


def is_team_admin(user):
    return (
        user.is_active
        and user.is_staff
        and (user.is_superuser or StaffMembership.objects.filter(user=user, role="admin").exists())
    )


def has_team_access(user):
    return (
        user.is_active
        and user.is_staff
        and (user.is_superuser or StaffMembership.objects.filter(user=user).exists())
    )


def managed_memberships(actor):
    queryset = StaffMembership.objects.select_related("user", "assigned_by")
    if actor.is_superuser:
        return queryset
    return queryset.filter(role="member", assigned_by=actor)


def managers():
    return (
        User.objects.filter(is_active=True, is_staff=True)
        .filter(Q(is_superuser=True) | Q(staff_membership__role="admin"))
        .distinct()
        .order_by("email", "username")
    )


class AssignmentFields(forms.Form):
    role = forms.ChoiceField(choices=[("admin", "Admin"), ("member", "Member")], initial="member")
    assigned_by = forms.ModelChoiceField(
        queryset=User.objects.none(), label="Assigned admin", empty_label="Choose an Admin"
    )
    is_active = forms.BooleanField(required=False, initial=True, label="Active account")

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if actor is not None:
            self.configure_actor(actor)

    def configure_actor(self, actor):
        if actor.is_superuser:
            self.fields["assigned_by"].queryset = managers()
            self.fields["assigned_by"].initial = actor
        else:
            self.fields.pop("role")
            self.fields.pop("assigned_by")

    def clean(self):
        values = super().clean()
        if values.get("role") == "admin" and values.get("assigned_by"):
            if not values["assigned_by"].is_superuser:
                self.add_error("assigned_by", "Only a Superadmin can assign an Admin.")
        return values


def existing_invitation_account(actor, email, *, for_update=False):
    """Resolve a manual invitation without replacing a candidate's account or credentials."""
    if recovery_quarantined():
        raise forms.ValidationError("Team invitations are unavailable during account recovery.")
    matches = User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email))
    if for_update:
        matches = matches.select_for_update()
    matches = list(matches.order_by("pk")[:2])
    if not matches:
        return None
    if len(matches) != 1 or matches[0].email.lower() != email:
        raise forms.ValidationError(
            "This email conflicts with an existing account. Contact a Superadmin."
        )
    user = matches[0]
    if user.pk == actor.pk or user.is_superuser:
        raise forms.ValidationError("This account cannot be added through a team invitation.")
    identity = {"subject_user_id": user.pk, "subject_joined_at": user.date_joined}
    if (
        DeletionRequest.objects.filter(**identity).exists()
        or DeletedAccountTombstone.objects.filter(**identity).exists()
    ):
        raise forms.ValidationError("This account is unavailable for a team invitation.")
    membership = StaffMembership.objects.filter(user=user).first()
    if membership:
        if membership.role != "member" or user.is_active:
            raise forms.ValidationError("This account is already on the team. Use Access or Edit.")
        if not actor.is_superuser:
            raise forms.ValidationError("Only a Superadmin can invite a deleted team member again.")
        return user
    if not user.is_active:
        raise forms.ValidationError("This account is inactive. Contact a Superadmin.")
    if user.is_staff or user.groups.exists() or user.user_permissions.exists():
        if not (actor.is_superuser and user.is_staff):
            raise forms.ValidationError("Only a Superadmin can invite an existing staff account.")
        return user
    if not (
        UserRole.objects.filter(user=user, role="candidate").exists()
        or CandidateProfile.objects.filter(user=user).exists()
    ):
        raise forms.ValidationError("This email belongs to another account. Contact a Superadmin.")
    return user


class AddMemberForm(forms.Form):
    full_name = forms.CharField(max_length=150, label="Name")
    email = forms.EmailField(label="Email")
    role = forms.ChoiceField(choices=[("admin", "Admin"), ("member", "Member")], initial="member")

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        if not actor.is_superuser:
            self.fields.pop("role")
        for name, field in self.fields.items():
            field.widget.attrs.update({"form": "team-add-form", "aria-label": field.label})
            if name != "role":
                field.widget.attrs["placeholder"] = field.label

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        existing_invitation_account(self.actor, email)
        return email


class SectionAccessForm(forms.Form):
    sections = forms.MultipleChoiceField(
        choices=list(SECTION_LABELS.items()),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Allowed sections",
    )


class EditMemberForm(AssignmentFields):
    full_name = forms.CharField(max_length=150, label="Name")


class ExistingStaffForm(AssignmentFields):
    user = forms.ModelChoiceField(
        queryset=User.objects.none(),
        label="Existing staff account",
        empty_label="Choose a staff account",
    )

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, actor=actor, **kwargs)
        self.fields["user"].queryset = User.objects.filter(
            is_staff=True,
            is_superuser=False,
            staff_membership__isnull=True,
        ).order_by("username")


@transaction.atomic
def assign_role(actor, user, role, assigned_by, active=True, *, sections=None):
    """The only role mutation path; re-check locks and authority on every write."""
    actor = User.objects.select_for_update().get(pk=actor.pk)
    if not is_team_admin(actor):
        raise PermissionDenied
    user = User.objects.select_for_update().get(pk=user.pk)
    old = StaffMembership.objects.select_for_update().filter(user=user).first()
    if user.is_superuser or user.pk == actor.pk:
        raise PermissionDenied("You cannot change your own access or a Superadmin account.")
    if role not in ROLE_GROUPS:
        raise PermissionDenied
    if sections is not None:
        if (
            role != "member"
            or not isinstance(sections, (list, tuple))
            or not all(
                isinstance(section, str) and section in SECTION_LABELS for section in sections
            )
        ):
            raise forms.ValidationError("Choose valid Member sections.")
        sections = list(dict.fromkeys(sections))
    if not actor.is_superuser:
        if (
            role != "member"
            or assigned_by.pk != actor.pk
            or (old and (old.role != "member" or old.assigned_by_id != actor.pk))
            or (
                not old
                and (user.is_staff or user.groups.exists() or user.user_permissions.exists())
            )
        ):
            raise PermissionDenied
    assigned_by = User.objects.select_for_update().get(pk=assigned_by.pk)
    if not is_team_admin(assigned_by) or (role == "admin" and not assigned_by.is_superuser):
        raise PermissionDenied("Choose an active Admin to manage this Member.")
    if old and old.role == "admin" and (role != "admin" or not active):
        if StaffMembership.objects.filter(assigned_by=user).exists():
            raise forms.ValidationError(
                "Reassign this Admin's Members before changing their access."
            )
    selected = (
        ALL_PERMISSIONS
        if role == "admin"
        else set().union(
            *(
                SECTION_PERMISSIONS.get(section, set())
                for section in (sections if sections is not None else old.sections if old else [])
            )
        )
    )
    permissions = Permission.objects.filter(
        content_type__app_label="talent",
        codename__in=selected,
    )
    if permissions.count() != len(selected):
        raise forms.ValidationError("The required workspace permissions are not installed.")
    group, _ = Group.objects.get_or_create(name=ROLE_GROUPS[role])
    group.permissions.set(permissions if role == "admin" else [])
    user.groups.set([group])
    user.user_permissions.set(permissions if role == "member" else [])
    user.is_staff = True
    if not actor.is_superuser and old:
        active = user.is_active
    user.is_active = active
    user.save(update_fields=["is_staff", "is_active"])
    membership_defaults = {"role": role, "assigned_by": assigned_by}
    if sections is not None:
        membership_defaults["sections"] = sections
    membership, _ = StaffMembership.objects.update_or_create(
        user=user,
        defaults=membership_defaults,
    )
    LogEntry.objects.log_actions(
        user_id=actor.pk,
        queryset=User.objects.filter(pk=user.pk),
        action_flag=CHANGE,
        change_message=f"Assigned staff role {role}; active={active}; manager={assigned_by.pk}.",
    )
    return membership


@transaction.atomic
def deactivate_team_member(actor, member_id, *, restore=False):
    actor = User.objects.select_for_update().get(pk=actor.pk)
    if not (actor.is_active and actor.is_staff and actor.is_superuser):
        raise PermissionDenied
    try:
        membership = StaffMembership.objects.select_for_update().get(pk=member_id)
    except (StaffMembership.DoesNotExist, ValueError, TypeError):
        raise Http404 from None
    user = User.objects.select_for_update().get(pk=membership.user_id)
    if user.is_superuser or user.pk == actor.pk:
        raise PermissionDenied
    if (
        not restore
        and membership.role == "admin"
        and StaffMembership.objects.filter(assigned_by=user).exists()
    ):
        raise forms.ValidationError("Reassign this Admin's Members before deleting their account.")
    if user.is_active != restore:
        user.is_active = restore
        user.save(update_fields=["is_active"])
        LogEntry.objects.log_actions(
            user_id=actor.pk,
            queryset=User.objects.filter(pk=user.pk),
            action_flag=CHANGE,
            change_message=(
                "Restored team account."
                if restore
                else "Moved team account to Deleted users. Account and records retained."
            ),
        )
    return membership


def install_team(site):
    original_urls = site.get_urls
    original_context = site.each_context

    def each_context(self, request):
        membership = (
            StaffMembership.objects.filter(user=request.user).first()
            if request.user.is_authenticated
            else None
        )
        role_label = (
            "Superadmin"
            if request.user.is_superuser
            else "Admin"
            if membership and membership.role == "admin"
            else "Member"
            if membership and membership.role == "member"
            else "Staff"
        )
        return {
            **original_context(request),
            "enter_team_access": has_team_access(request.user),
            "enter_staff_role": role_label,
        }

    site.each_context = MethodType(each_context, site)

    @sensitive_post_parameters("password1", "password2")
    @require_http_methods(["GET", "POST"])
    def team(request):
        if not has_team_access(request.user):
            raise PermissionDenied
        can_manage = is_team_admin(request.user)
        action = (
            request.POST.get("action", "")
            if request.method == "POST"
            else request.GET.get("action", "")
        )
        if action in {"delete", "restore"}:
            if request.method != "POST" or not request.user.is_superuser:
                raise PermissionDenied
            try:
                deactivate_team_member(
                    request.user, request.POST.get("member"), restore=action == "restore"
                )
                messages.success(
                    request,
                    "User restored." if action == "restore" else "User moved to Deleted users.",
                )
                return redirect(
                    "/admin/team/" if action == "restore" else "/admin/team/?state=inactive"
                )
            except forms.ValidationError as error:
                messages.error(request, " ".join(error.messages))
                return redirect("admin:enter_team")
        form = None
        target = None
        if action in {"add", "edit", "assign", "access"}:
            if not can_manage or (action == "assign" and not request.user.is_superuser):
                raise PermissionDenied
            data = request.POST if request.method == "POST" else None
            if action in {"edit", "access"}:
                try:
                    target = managed_memberships(request.user).get(
                        pk=request.POST.get("member") or request.GET.get("member")
                    )
                except (StaffMembership.DoesNotExist, ValueError, TypeError):
                    raise Http404 from None
                if action == "access" and target.role != "member":
                    raise PermissionDenied
                form = EditMemberForm(
                    data,
                    actor=request.user,
                    initial={
                        "full_name": target.user.get_full_name() or target.user.username,
                        "role": target.role,
                        "assigned_by": target.assigned_by_id,
                        "is_active": target.user.is_active,
                    },
                )
                if action == "access":
                    form = SectionAccessForm(data, initial={"sections": target.sections})
                else:
                    for field in form.fields.values():
                        field.widget.attrs["form"] = "team-edit-form"
                    if "assigned_by" in form.fields:
                        form.fields["assigned_by"].widget = forms.HiddenInput()
                    form.fields["full_name"].widget.attrs["aria-label"] = "Member name"
                    if "role" in form.fields:
                        form.fields["role"].widget.attrs["aria-label"] = "Member role"
            else:
                form_type = AddMemberForm if action == "add" else ExistingStaffForm
                form = form_type(data, actor=request.user)
            if request.method == "POST" and form.is_valid():
                values = form.cleaned_data
                try:
                    with transaction.atomic():
                        if action == "add":
                            actor = User.objects.select_for_update().get(pk=request.user.pk)
                            if not is_team_admin(actor):
                                raise PermissionDenied
                            user = existing_invitation_account(
                                actor, values["email"], for_update=True
                            )
                            if user is None:
                                user = User.objects.create_user(
                                    username=values["email"],
                                    email=values["email"],
                                    first_name=values["full_name"],
                                    password=secrets.token_urlsafe(48),
                                )
                        elif action == "assign":
                            user = values["user"]
                        else:
                            user = target.user
                        if action == "access":
                            locked = StaffMembership.objects.select_for_update().get(pk=target.pk)
                            # Re-check ownership inside assign_role before this transaction commits.
                            locked.sections = values["sections"]
                            locked.save(update_fields=["sections", "updated_at"])
                        assign_role(
                            request.user,
                            user,
                            values.get("role", "member"),
                            (
                                target.assigned_by
                                if action == "access"
                                else values.get("assigned_by", request.user)
                            ),
                            (
                                user.is_active
                                if action == "access"
                                else values.get("is_active", True)
                            ),
                            sections=(
                                ["candidates"]
                                if action == "add" and values.get("role", "member") == "member"
                                else None
                            ),
                        )
                        if action == "add":
                            _send_account_email(
                                user,
                                AccountActionToken.Purpose.RESET_PASSWORD,
                                "reset-password",
                                "Join your Enter recruitment team",
                                "You have been added to your Enter recruitment team. "
                                "Choose your password using the link below. Then sign in at "
                                + request.build_absolute_uri("/workspace/"),
                                settings.PASSWORD_RESET_TOKEN_TTL_SECONDS,
                                html_template="emails/team_invitation.html",
                            )
                        if action == "edit":
                            user.first_name = values["full_name"]
                            user.last_name = ""
                            user.save(update_fields=["first_name", "last_name"])
                    if action == "add":
                        notice = (
                            "Member added. Email delivery is disabled in this local preview."
                            if settings.DEBUG and settings.APP_ENV == "local"
                            else "Member added and invitation sent."
                        )
                        messages.success(request, notice)
                    else:
                        messages.success(request, "Team account saved.")
                    return redirect("admin:enter_team")
                except forms.ValidationError as error:
                    form.add_error(None, error)
                except AccountEmailDeliveryError:
                    form.add_error(None, "Invitation could not be sent. Please try again.")
                except IntegrityError:
                    form.add_error(None, "This account has changed. Refresh and try again.")
        elif request.method == "POST":
            raise PermissionDenied

        memberships = StaffMembership.objects.select_related("user", "assigned_by")
        if not request.user.is_superuser and is_team_admin(request.user):
            memberships = memberships.filter(Q(user=request.user) | Q(assigned_by=request.user))
        elif not can_manage:
            manager = request.user.staff_membership.assigned_by
            memberships = memberships.filter(Q(user=manager) | Q(assigned_by=manager))
        records = [
            {
                "user": u,
                "role": "superadmin",
                "label": "Superadmin",
                "manager": "—",
                "id": None,
                "editable": False,
            }
            for u in User.objects.filter(is_superuser=True, is_staff=True).order_by("username")
        ]
        editable_ids = (
            set(managed_memberships(request.user).values_list("pk", flat=True))
            if can_manage
            else set()
        )
        records += [
            {
                "user": m.user,
                "role": m.role,
                "label": "Member" if m.role == "member" else m.get_role_display(),
                "manager": m.assigned_by.get_full_name()
                or m.assigned_by.email
                or m.assigned_by.username,
                "id": m.pk,
                "editable": m.pk in editable_ids and m.user_id != request.user.pk,
                "access_editable": m.role == "member" and m.pk in editable_ids,
            }
            for m in memberships.order_by("user__first_name", "user__email")
        ]
        state = "inactive" if request.GET.get("state") == "inactive" else "active"
        if action == "edit" and target:
            state = "active" if target.user.is_active else "inactive"
        active_count = sum(row["user"].is_active for row in records)
        inactive_count = len(records) - active_count
        records = [row for row in records if row["user"].is_active == (state == "active")]
        counts = {
            key: sum(row["role"] == key for row in records)
            for key in ("superadmin", "admin", "member")
        }
        role = request.GET.get("role", "")
        query = request.GET.get("q", "").strip()[:150]
        if role in counts:
            records = [row for row in records if row["role"] == role]
        if query:
            records = [
                row
                for row in records
                if query.casefold()
                in (
                    row["user"].get_full_name()
                    + " "
                    + row["user"].email
                    + " "
                    + row["user"].username
                ).casefold()
            ]
        from django.core.paginator import Paginator

        page_number = request.GET.get("page")
        if action == "edit" and target:
            page_number = next(
                (index // 50 + 1 for index, row in enumerate(records) if row["id"] == target.pk), 1
            )
        page = Paginator(records, 50).get_page(page_number)
        return TemplateResponse(
            request,
            "admin/enter/team.html",
            {
                **site.each_context(request),
                "title": "Your recruitment team",
                "rows": page,
                "counts": counts,
                "all_count": sum(counts.values()),
                "active_count": active_count,
                "inactive_count": inactive_count,
                "state": state,
                "selected_role": role,
                "query": query,
                "can_manage": can_manage,
                "team_form": form,
                "team_action": action,
                "target": target,
                "opts": None,
            },
        )

    @require_GET
    def account_settings(request):
        return TemplateResponse(
            request,
            "admin/enter/account_settings.html",
            {
                **site.each_context(request),
                "title": "Account settings",
            },
        )

    def urls():
        return [
            path("team/", site.admin_view(team), name="enter_team"),
            path("account/", site.admin_view(account_settings), name="enter_account_settings"),
        ] + original_urls()

    site.get_urls = urls
