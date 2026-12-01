from odoo import fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    solfix_contract_ids = fields.One2many("solfix.contract", "opportunity_id", string="Contratos")
    solfix_contract_count = fields.Integer(compute="_compute_solfix_contract_count")

    def _compute_solfix_contract_count(self):
        for lead in self:
            lead.solfix_contract_count = len(lead.solfix_contract_ids)

    def action_view_solfix_contracts(self):
        self.ensure_one()
        return self.solfix_contract_ids._action_open_list(self.env._("Contratos"))
