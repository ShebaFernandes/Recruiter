"""Production binding of the rehearsed remaining sequence; imported by an approved launcher.

No top-level activation. All host/image constants belong to the separately pinned native adapter.
"""

import copy
import hashlib
import json
import shlex
import time
from pathlib import Path

import api_activation_sequence as sequence
import api_baseline_contract as pins
import job_alert_replacement as gates
import release_data_audit


class RemainingSequence:
    def execute_python(self, name, source, payload):
        return self.host.out(
            ["docker", "exec", "-i", name, "python", "-c", source],
            input=json.dumps(payload),
            timeout=510,
        )

    def payload(self, mode):
        return {
            "mode": mode,
            "run_id": "enter-hybrid-production-20261216-r1",
            "fixtures": json.loads((self.host.P / "fixtures.json").read_text()),
        }

    def monitor_hashes(self):
        return {
            k: hashlib.sha256(p.read_bytes()).hexdigest()
            for k, p in {
                "ops_environment_sha256": self.host.O,
                "monitor_source_sha256": Path(
                    "/var/lib/enter-mumbai-production-prep/ops/monitor_safe.py"
                ),
                "backup_source_sha256": Path(
                    "/var/lib/enter-mumbai-production-prep/ops/backup_safe.py"
                ),
            }.items()
        }

    def verify_monitor(self, run=False):
        if run:
            self.host.run(["systemctl", "start", "enter-monitor.service"], timeout=60)
        state = dict(
            x.split("=", 1)
            for x in self.host.out(
                ["systemctl", "show", "enter-monitor.service", "-p", "ActiveState", "-p", "Result"]
            ).splitlines()
        )
        gates.require(
            state == {"Result": "success", "ActiveState": "inactive"}, "monitor_not_successful"
        )
        env = {}
        for line in self.host.O.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                key, value = line.split("=", 1)
                values = shlex.split(value)
                env[key] = values[0] if values else ""
        base = Path(env["ENTER_BACKUP_STATE_FILE"])
        receipts = {}
        for kind in ["hourly", "daily", "recovery"]:
            p = base.with_name(base.stem + "-" + kind + base.suffix)
            receipts[kind] = {"exists": p.is_file(), **json.loads(p.read_text())}
        sequence.monitoring_admission(
            receipts,
            now=time.time(),
            target_running=self.host.inspect(self.host.OLD)["State"]["Running"],
            service_succeeded=True,
        )
        return env

    def preflight_remaining(self):
        gates.require((self.host.P / "control.json").is_file(), "monitor_control_missing")
        env = self.verify_monitor()
        source = (self.host.P / "verify_synthetic_resume_release.py").read_text()
        snap = (self.host.P / "release_snapshot_script.py").read_text()
        compile(source, "frozen-upload-verifier", "exec")
        compile(snap, "frozen-preservation-snapshot", "exec")
        gates.require(
            "PREFLIGHT_PASS"
            in self.execute_python(self.host.OLD, source, self.payload("preflight")),
            "synthetic_preflight_failed",
        )
        m = Path("/var/lib/enter-mumbai-production-prep/ops/monitor_safe.py").read_bytes()
        b = Path("/var/lib/enter-mumbai-production-prep/ops/backup_safe.py").read_bytes()
        hashes = self.monitor_hashes()
        policy = sequence.monitoring_contract(
            environment_keys=set(env),
            public_urls={k: env[k] for k in ["ENTER_FRONTEND_URL", "ENTER_HTTPS_URL"]},
            original_ops_sha256=hashes["ops_environment_sha256"],
            monitor_source=m,
            monitor_sha256=hashes["monitor_source_sha256"],
            backup_source=b,
            backup_sha256=hashes["backup_source_sha256"],
            retained_name=self.host.OLD,
            probe_service="backend-candidate-release",
        )
        old = self.host.inspect(self.host.OLD)
        projected = copy.deepcopy(old)
        projected["Name"] = "/" + self.host.NEW
        pins.proposal(
            self.host.baseline,
            serving=old,
            warm=projected,
            gateway_upstream=self.host.SERVICE,
            compose_bytes=self.host.C.read_bytes(),
            gateway_bytes=self.proposed,
            monitoring=policy,
        )
        target = self.host.P / "verified-live-baseline.json"
        target.touch(mode=0o600, exist_ok=False)
        gates.atomic_write(target, b"{}")
        gates.require(target.read_bytes() == b"{}", "baseline_destination_unwritable")
        before = json.loads(self.execute_python(self.host.OLD, snap, {}))
        self.prepared_result = target
        return {
            "validated_steps": [
                "traffic",
                "monitoring",
                "upload",
                "admin",
                "test_records",
                "baseline",
                "rollback",
            ],
            "script_source": source,
            "script_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "snapshot_source": snap,
            "data_before": before,
            "baseline": self.host.baseline,
            "monitor_policy": policy,
            "monitor_hashes": hashes,
        }

    def post_switch_monitoring(self, plan):
        gates.require(self.monitor_hashes() == plan["monitor_hashes"], "monitoring_drift")
        self.verify_monitor(run=True)
        self.verify_public(self.host.NEW)
        self.host.v.atomic_write(
            self.host.P / "control.json",
            json.dumps({"phase": "rules_active_verification", "warm_started": True}).encode(),
        )

    def verify_fresh_uploads(self, plan):
        source = plan["script_source"]
        gates.require(
            hashlib.sha256(source.encode()).hexdigest() == plan["script_sha256"],
            "verification_source_drift",
        )
        text = self.execute_python(self.host.NEW, source, self.payload("verify"))
        (self.host.P / "synthetic-verification.log").write_text(text)
        lines = [x for x in text.splitlines() if x.startswith("EXTRACTION_VERIFICATION_PASS ")]
        gates.require(len(lines) == 1, "missing_unique_verification_receipt")
        return json.loads(lines[0].split(" ", 1)[1])

    def verify_admin_and_test_records(self, plan, uploaded):
        gates.require(
            uploaded["status"] == "PASS" and len(uploaded["admin"]) == 2,
            "both_admin_sections_not_verified",
        )
        gates.require(
            uploaded["independent_same_email_resumes"]
            and uploaded["new_ai_requests"] == 0
            and uploaded["synthetic_notification_and_receipt_held"],
            "synthetic_record_gate",
        )
        code = """
import json,sys,os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django;django.setup()
from django.db import connection
from rest_framework.authtoken.models import Token
from talent.models import EnquiryNotification
from django.contrib.auth.models import User
p=json.load(sys.stdin)
with connection.cursor() as c:c.execute('SET default_transaction_read_only=on')
uid=p['retained_labelled_synthetic_records']['user_id']
assert not Token.objects.filter(user_id=uid).exists()
assert User.objects.get(pk=uid).email.endswith('@example.invalid')
holds=list(range(20,36))+[41,42,43,44,49,50,51,53,54,57,58,59]
assert EnquiryNotification.objects.filter(
 pk__in=holds,held=True,sent_at__isnull=True).count()==28
print('RECORDS_PASS')
"""
        gates.require(
            "RECORDS_PASS" in self.execute_python(self.host.NEW, code, uploaded),
            "test_credentials_or_historical_holds",
        )

    def prepare_and_verify_baseline(self, plan, uploaded):
        old, new = self.host.inspect(self.host.OLD), self.host.inspect(self.host.NEW)
        proposed = pins.proposal(
            plan["baseline"],
            serving=old,
            warm=new,
            gateway_upstream=self.host.SERVICE,
            compose_bytes=self.host.C.read_bytes(),
            gateway_bytes=self.host.G.read_bytes(),
            monitoring=plan["monitor_policy"],
        )
        self.host.check_source(self.host.OLD)
        self.host.check_source(self.host.NEW)
        observed = {
            "gateway_backend_routes": [
                x.strip().split()[1].split(":")[0]
                for x in self.host.G.read_text().splitlines()
                if x.strip().startswith("reverse_proxy ") and x.strip().endswith(":8000")
            ],
            "monitoring_hashes": self.monitor_hashes(),
            "active_api_policy": {
                k: proposed["active_api"][k] for k in ["image_id", "resources", "healthcheck"]
            },
            "standby_api": {
                **{
                    k: proposed["standby_api"][k]
                    for k in ["image_id", "hashes", "resources", "healthcheck"]
                },
                "healthy": old["State"]["Health"]["Status"] == "healthy",
            },
        }
        # Validate actual inspection, not just the projected proposal.
        for label, row in [("active_api_policy", new), ("standby_api", old)]:
            observed[label].update(
                image_id=row["Image"],
                healthcheck=row["Config"]["Healthcheck"],
                resources={k: row["HostConfig"].get(k) for k in observed[label]["resources"]},
            )
        gates.require(all(pins.active_checks(proposed, observed).values()), "final_baseline_policy")
        return proposed

    def final_acceptance(self, plan, uploaded, proposed):
        self.safety_gate()
        self.verify_monitor(run=True)
        self.verify_public(self.host.NEW)
        after = json.loads(
            self.execute_python(
                self.host.NEW,
                plan["snapshot_source"],
                {
                    "max_resume_id": plan["data_before"]["max_resume_id"],
                    "pending_resume_ids": plan["data_before"]["pending_resume_ids"],
                },
            )
        )
        audit = release_data_audit.compare(
            plan["data_before"], after, fresh_resume_owners=after["fresh_resume_owners"]
        )
        gates.require(not audit["requires_review"], "existing_data_requires_review")
        (self.host.P / "preservation-result.json").write_text(json.dumps(audit))

    def record_sequence_success(self, plan, uploaded, proposed):
        gates.atomic_write(self.prepared_result, json.dumps(proposed).encode())
        gates.require(
            json.loads(self.prepared_result.read_bytes()) == proposed, "baseline_readback"
        )
        (self.host.P / "activation-PASS.json").write_text(
            json.dumps(
                {
                    "status": "PASS",
                    "probes": self.health,
                    "uploaded": uploaded,
                    "old_api_retained": True,
                    "gemini_disabled": True,
                },
                indent=2,
            )
        )

    def verify_post_switch_rollback(self, plan):
        self.rollback_mode = True
        self.verify_serving_health()
        self.verify_public(self.host.OLD)
        gates.require(self.host.G.read_bytes() == self.before, "rollback_gateway_not_original")
        self.validate_originals(self.host.original)
