from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class CrmLead(models.Model):
    _inherit = "crm.lead"

    is_review_stage = fields.Boolean(related="stage_id.is_review_stage")
    can_act_on_stage = fields.Boolean(
        string="Puede mover la etapa",
        compute="_compute_can_act_on_stage",
        help="El usuario actual puede enviar, aprobar o rechazar en la etapa actual.",
    )
    rejection_cause = fields.Text(
        string="Causa del rechazo",
        copy=False,
        help="La escribe el revisor antes de pulsar Rechazar. Mientras tenga texto "
        "no se puede aprobar.",
    )
    last_rejection = fields.Text(string="Último rechazo", readonly=True, copy=False)
    last_rejection_date = fields.Datetime(
        string="Fecha del último rechazo", readonly=True, copy=False
    )
    last_approval_date = fields.Datetime(
        string="Fecha de la última aprobación", readonly=True, copy=False
    )
    doc_approved_1 = fields.Boolean(
        string="Documentación aprobada (revisión 1)", readonly=True, copy=False, tracking=True
    )
    doc_approved_2 = fields.Boolean(
        string="Documentación aprobada (revisión 2)", readonly=True, copy=False, tracking=True
    )
    flow_log_ids = fields.One2many(
        "crm.lead.flow.log", "lead_id", string="Registro del flujo", readonly=True
    )
    rejection_count = fields.Integer(
        string="Rechazos", compute="_compute_rejection_count"
    )
    next_stage_is_won = fields.Boolean(
        string="La siguiente etapa es Ganado", compute="_compute_next_stage_is_won"
    )
    # ---------------------------------------------------------------- clasificación
    # Los nombres x_ se mantienen para conservar los datos de los campos que se
    # crearon antes en modo desarrollador.
    x_linea_negocio = fields.Selection(
        [
            ("solfix", "SOLFIX"),
            ("camaras", "Cámaras"),
            ("intan", "INTAN"),
            ("diputacion", "Diputación"),
            ("nec", "NEC"),
            ("fadeta", "FADETA"),
        ],
        string="Línea",
        tracking=True,
    )
    x_linea = fields.Selection(
        [
            ("venta", "Venta"),
            ("arrendamiento", "Arrendamiento"),
            ("mantenimiento", "Mantenimiento"),
            ("renting", "Renting"),
            ("demo", "Demo"),
            ("otros", "Otros"),
        ],
        string="Tipología",
        tracking=True,
    )

    # ---------------------------------------------------------------- replanteo
    x_replanteo = fields.Binary(string="Replanteo de instalación", attachment=True, copy=False)
    x_replanteo_nombre = fields.Char(string="Nombre del replanteo", copy=False)

    # ---------------------------------------------------------------- estado comercial
    x_estado_comercial = fields.Selection(
        [
            ("pendiente_instalacion", "En instalación"),
            ("instalado", "Instalado"),
            ("pendiente_facturar", "Pendiente de facturar"),
            ("facturado", "Instalado facturado"),
            ("pagado", "Instalado pagado"),
            ("facturado_sin_instalar", "Facturado sin instalar"),
            ("demo_devuelta", "Demo devuelta"),
            ("baja", "Baja plataforma"),
        ],
        string="Estado comercial",
        tracking=True,
        copy=False,
    )

    # ---------------------------------------------------------------- contrato e instalación
    x_num_contrato = fields.Char(string="Nº contrato", copy=False, tracking=True)
    x_expediente = fields.Char(string="Expediente", copy=False)
    x_fecha_contrato = fields.Date(string="Fecha de contrato", copy=False)
    x_meses = fields.Integer(string="Meses")
    x_cuota_mes = fields.Float(string="Cuota mensual")
    x_fecha_fin = fields.Date(
        string="Fecha fin",
        compute="_compute_x_fecha_fin",
        store=True,
        help="Fecha de contrato más los meses.",
    )
    x_fecha_sol_inst = fields.Date(string="Solicitada fecha de instalación", copy=False)
    x_fecha_inst_prev = fields.Date(string="Fecha de instalación prevista", copy=False)
    x_fecha_instalado = fields.Date(string="Fecha de instalación", copy=False)
    x_grupo_whatsapp = fields.Char(string="Grupo de WhatsApp", copy=False)

    @api.depends("x_fecha_contrato", "x_meses")
    def _compute_x_fecha_fin(self):
        for lead in self:
            if lead.x_fecha_contrato and lead.x_meses:
                lead.x_fecha_fin = lead.x_fecha_contrato + relativedelta(months=lead.x_meses)
            else:
                lead.x_fecha_fin = False

    @api.model
    def _solfix_recompute_fecha_fin(self):
        """Recalcula la fecha fin de las oportunidades que ya tenían fecha de contrato
        y meses (datos cargados cuando los campos estaban en modo desarrollador)."""
        leads = self.with_context(active_test=False).search(
            [("x_fecha_contrato", "!=", False), ("x_meses", "!=", 0)]
        )
        leads._compute_x_fecha_fin()

    @api.model_create_multi
    def create(self, vals_list):
        leads = super().create(vals_list)
        for lead in leads.filtered(lambda l: l.type == "opportunity" and l.stage_id):
            lead._flow_entry_activity(lead.stage_id)
        return leads

    @api.depends_context("uid")
    @api.depends("stage_id", "stage_id.is_review_stage", "stage_id.responsible_group_id")
    def _compute_can_act_on_stage(self):
        user = self.env.user
        is_admin = user.has_group("base.group_system")
        for lead in self:
            lead.can_act_on_stage = is_admin or lead.stage_id._flow_user_is_responsible(user)

    @api.depends("flow_log_ids.action")
    def _compute_rejection_count(self):
        for lead in self:
            lead.rejection_count = len(
                lead.flow_log_ids.filtered(lambda log: log.action == "reject")
            )

    @api.depends("stage_id", "team_id")
    def _compute_next_stage_is_won(self):
        for lead in self:
            stages = lead._flow_stages() if lead.stage_id else self.env["crm.stage"]
            ids = list(stages.ids)
            if lead.stage_id.id in ids and ids.index(lead.stage_id.id) + 1 < len(ids):
                lead.next_stage_is_won = stages[ids.index(lead.stage_id.id) + 1].is_won
            else:
                lead.next_stage_is_won = False

    def _flow_stages(self):
        self.ensure_one()
        return self.env["crm.stage"].search(
            ["|", ("team_ids", "in", self.team_id.ids), ("team_ids", "=", False)],
            order="sequence, id",
        )

    def _flow_check(self):
        self.ensure_one()
        if self.type != "opportunity":
            raise UserError(self.env._("Solo se pueden mover oportunidades."))
        if not self.active or self.won_status != "pending":
            raise UserError(self.env._("La oportunidad ya está ganada o perdida."))
        if not self.can_act_on_stage:
            raise UserError(
                self.env._(
                    "No tienes permiso para mover la oportunidad desde la etapa %s.",
                    self.stage_id.name,
                )
            )
        stages = self._flow_stages()
        if self.stage_id not in stages:
            raise UserError(
                self.env._("La etapa actual no pertenece al flujo del equipo de ventas.")
            )
        return stages

    def _flow_move(self, stages, step, action, cause=False):
        self.ensure_one()
        position = list(stages.ids).index(self.stage_id.id) + step
        if position < 0:
            raise UserError(self.env._("La oportunidad ya está en la primera etapa."))
        if position >= len(stages):
            raise UserError(self.env._("No hay una etapa siguiente."))
        origin, target = self.stage_id, stages[position]
        # Bypass the "stage is locked" check of write()
        self.with_context(solfix_flow_move=True).write({"stage_id": target.id})
        self.env["crm.lead.flow.log"].sudo().create(
            {
                "lead_id": self.id,
                "action": action,
                "stage_from_id": origin.id,
                "stage_to_id": target.id,
                "cause": cause,
                "user_id": self.env.user.id,
            }
        )
        return origin, target

    def _flow_check_requirements(self):
        self.ensure_one()
        stage = self.stage_id
        if stage.require_activities_done and self.activity_ids:
            raise UserError(
                self.env._(
                    "Completa las actividades pendientes antes de avanzar: %s",
                    ", ".join(self.activity_ids.mapped(lambda a: a.summary or a.activity_type_id.name)),
                )
            )
        if stage.require_replanteo and not self.x_replanteo:
            raise UserError(
                self.env._("Debe adjuntar el replanteo de instalación antes de avanzar.")
            )
        if stage.require_attachment:
            count = self.env["ir.attachment"].sudo().search_count(
                [("res_model", "=", "crm.lead"), ("res_id", "=", self.id)]
            )
            if not count:
                raise UserError(
                    self.env._("Adjunta al menos un documento antes de avanzar desde %s.", stage.name)
                )

    def _flow_close_my_activities(self):
        self.ensure_one()
        mine = self.activity_ids.filtered(lambda a: a.user_id == self.env.user)
        if mine:
            mine.action_feedback(feedback=self.env._("Cerrada al mover la oportunidad con el flujo."))

    def _flow_entry_activity(self, stage):
        self.ensure_one()
        user = stage.entry_activity_user_id or self.user_id or self.env.user
        pending = set(self.activity_ids.mapped("activity_type_id").ids)
        for activity_type in stage.entry_activity_type_ids:
            if activity_type.id in pending:
                continue
            self.activity_schedule(
                activity_type_id=activity_type.id,
                summary=activity_type.summary or activity_type.name,
                user_id=user.id,
            )

    def action_flow_submit(self):
        for lead in self:
            stages = lead._flow_check()
            if lead.is_review_stage:
                raise UserError(
                    self.env._("En una etapa de revisión hay que aprobar o rechazar.")
                )
            lead._flow_check_requirements()
            origin, target = lead._flow_move(stages, 1, "submit")
            lead._flow_entry_activity(target)
            lead.message_post(
                body=self.env._(
                    "Enviado: %(origin)s → %(target)s",
                    origin=origin.name, target=target.name,
                )
            )
        return True

    def action_flow_approve(self):
        for lead in self:
            stages = lead._flow_check()
            if not lead.is_review_stage:
                raise UserError(self.env._("La etapa actual no es de revisión."))
            if (lead.rejection_cause or "").strip():
                raise UserError(
                    self.env._(
                        "Hay una causa de rechazo escrita. Bórrala para aprobar o pulsa Rechazar."
                    )
                )
            lead._flow_check_requirements()
            review_stages = stages.filtered("is_review_stage")
            review_number = list(review_stages.ids).index(lead.stage_id.id) + 1
            lead._flow_close_my_activities()
            origin, target = lead._flow_move(stages, 1, "approve")
            lead._flow_entry_activity(target)
            vals = {
                "last_rejection": False,
                "last_approval_date": fields.Datetime.now(),
            }
            if review_number == 1:
                vals["doc_approved_1"] = True
            elif review_number == 2:
                vals["doc_approved_2"] = True
            lead.write(vals)
            lead.message_post(
                body=self.env._(
                    "APROBADO en %(origin)s → %(target)s",
                    origin=origin.name, target=target.name,
                )
            )
        return True

    def action_flow_reject(self):
        for lead in self:
            stages = lead._flow_check()
            if not lead.is_review_stage:
                raise UserError(self.env._("La etapa actual no es de revisión."))
            cause = (lead.rejection_cause or "").strip()
            if not cause:
                raise UserError(
                    self.env._("Escribe la causa del rechazo antes de rechazar.")
                )
            lead._flow_close_my_activities()
            origin, target = lead._flow_move(stages, -1, "reject", cause=cause)
            fix_type = self.env.ref("solfix_crm_flujo.mail_activity_type_fix_errors", raise_if_not_found=False)
            lead.activity_schedule(
                activity_type_id=fix_type.id if fix_type else False,
                summary=self.env._("Subsanar errores"),
                note=cause,
                user_id=(lead.user_id or self.env.user).id,
                date_deadline=fields.Date.context_today(lead) + timedelta(days=1),
            )
            now = fields.Datetime.now()
            local_now = fields.Datetime.context_timestamp(lead, now)
            lead.write(
                {
                    "rejection_cause": False,
                    "last_rejection_date": now,
                    "last_rejection": self.env._(
                        "Rechazado en %(stage)s el %(date)s por %(user)s:\n%(cause)s",
                        stage=origin.name,
                        date=local_now.strftime("%d/%m/%Y %H:%M"),
                        user=self.env.user.name,
                        cause=cause,
                    ),
                }
            )
            lead.message_post(
                body=self.env._(
                    "RECHAZADO en %(origin)s → vuelve a %(target)s. Causa: %(cause)s",
                    origin=origin.name, target=target.name, cause=cause,
                )
            )
        return True

    def write(self, vals):
        if (
            "stage_id" in vals
            and not self.env.context.get("solfix_flow_move")
            and not self.env.su
            and not self.env.user.has_group("sales_team.group_sale_manager")
        ):
            moved = self.filtered(
                lambda lead: lead.type == "opportunity" and lead.stage_id.id != vals["stage_id"]
            )
            if moved:
                raise UserError(
                    self.env._(
                        "La etapa solo se puede cambiar con los botones del flujo "
                        "(Enviar a revisión, Aprobar, Rechazar)."
                    )
                )
        return super().write(vals)
