import unicodedata

from odoo import api, models

PRODUCT_TAGS = ["Cámaras", "Pasos de peatones", "Foto semáforo", "Residuos", "Megafonía"]


def _plain(text):
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).strip().lower()


class CrmTag(models.Model):
    _inherit = "crm.tag"

    @api.model
    def _solfix_ensure_product_tags(self):
        """Crea las etiquetas de producto que falten. Si ya existe una con el mismo
        nombre sin tildes (p. ej. «Camaras»), la renombra en lugar de duplicarla."""
        existing = {_plain(tag.name): tag for tag in self.with_context(active_test=False).search([])}
        for name in PRODUCT_TAGS:
            tag = existing.get(_plain(name))
            if not tag:
                self.create({"name": name})
            elif tag.name != name:
                tag.name = name
