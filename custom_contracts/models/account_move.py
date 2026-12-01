from odoo import fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    solfix_contract_id = fields.Many2one(
        "solfix.contract", string="Contrato", copy=False, index="btree_not_null", readonly=True
    )
