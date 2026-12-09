from odoo import api, fields, models


class CrmStage(models.Model):
    _inherit = "crm.stage"

    is_review_stage = fields.Boolean(
        string="Etapa de revisión",
        help="En esta etapa el responsable aprueba (pasa a la siguiente etapa) o "
        "rechaza con una causa (vuelve a la etapa anterior).",
    )
    responsible_group_id = fields.Many2one(
        "res.groups",
        string="Grupo responsable",
        help="Usuarios que pueden mover la oportunidad desde esta etapa "
        "(enviar a revisión, aprobar o rechazar).\n"
        "Si se deja vacío: en etapas de revisión, Ventas / Administrador; "
        "en el resto, cualquier usuario de Ventas.",
    )
    require_activities_done = fields.Boolean(
        string="Exigir actividades hechas",
        help="No deja avanzar desde esta etapa mientras la oportunidad tenga "
        "actividades pendientes (p. ej. cargar documentos, licencias, contratos).",
    )
    require_attachment = fields.Boolean(
        string="Exigir documento adjunto",
        help="No deja avanzar desde esta etapa si la oportunidad no tiene al menos "
        "un documento adjunto.",
    )
    require_replanteo = fields.Boolean(
        string="Exigir replanteo",
        help="No deja avanzar desde esta etapa si la oportunidad no tiene adjunto "
        "el replanteo de instalación.",
    )
    entry_activity_type_ids = fields.Many2many(
        "mail.activity.type",
        "crm_stage_entry_activity_type_rel",
        "stage_id",
        "activity_type_id",
        string="Actividades al entrar",
        domain="['|', ('res_model', '=', False), ('res_model', '=', 'crm.lead')]",
        help="Actividades que se crean cuando la oportunidad llega a esta etapa: al "
        "crearla en esta etapa o al avanzar con los botones del flujo. No se crean "
        "cuando vuelve a esta etapa por un rechazo.",
    )
    entry_activity_user_id = fields.Many2one(
        "res.users",
        string="Responsable de la actividad",
        help="A quién se asigna la actividad al entrar. Vacío: al comercial de la oportunidad.",
    )

    @api.model
    def _solfix_mark_review_stages(self):
        self.search([("name", "=ilike", "revisi%")]).write({"is_review_stage": True})

    @api.model
    def _solfix_set_initial_stage_activities(self):
        """Asigna a la primera etapa las actividades de carga de documentos, contratos y
        licencias (antes eran automatizaciones), solo si no tiene ninguna configurada."""
        stage = self.search([("name", "=ilike", "nuevo")], order="sequence, id", limit=1)
        if not stage:
            stage = self.search([("is_won", "=", False)], order="sequence, id", limit=1)
        types = self.env["mail.activity.type"]
        for xmlid in (
            "solfix_crm_flujo.mail_activity_type_load_documents",
            "solfix_crm_flujo.mail_activity_type_load_contracts",
            "solfix_crm_flujo.mail_activity_type_load_licenses",
        ):
            types |= self.env.ref(xmlid, raise_if_not_found=False) or types
        if stage and types and not stage.entry_activity_type_ids:
            stage.entry_activity_type_ids = types

    def _flow_user_is_responsible(self, user):
        if not self:
            return False
        self.ensure_one()
        if self.responsible_group_id:
            return self.responsible_group_id in user.all_group_ids
        default = (
            "sales_team.group_sale_manager" if self.is_review_stage
            else "sales_team.group_sale_salesman"
        )
        return user.has_group(default)
