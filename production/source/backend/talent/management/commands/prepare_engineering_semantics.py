from django.conf import settings
from django.core.management.base import BaseCommand

from talent.semantic_search import MODEL_ID, MODEL_REVISION, embed, load_model


class Command(BaseCommand):
    help = "Download a pinned public local embedding model; never uploads candidate information."

    def handle(self, *args, **options):
        from huggingface_hub import snapshot_download

        snapshot_download(
            MODEL_ID,
            revision=MODEL_REVISION,
            local_dir=settings.ENGINEERING_EMBEDDING_PATH,
            allow_patterns=["config.json", "model.safetensors", "tokenizer.json", "modules.json"],
        )
        load_model.cache_clear()
        embed(["Synthetic model preparation check"])
        self.stdout.write(self.style.SUCCESS("Local engineering semantic model is ready."))
