from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

PERIODICITY = [
    ("1", "Mensual"),
    ("3", "Trimestral"),
    ("6", "Semestral"),
    ("12", "Anual"),
]

CONTRACT_TYPES = [
    ("arrendamiento", "Arrendamiento"),
    ("mantenimiento", "Mantenimiento"),
    ("renting", "Renting"),
    ("otro", "Otro"),
]

MAX_CATCH_UP = 24


class SolfixContract(models.Model):
    _name = "solfix.contract"
    _description = "Contrato con cuotas"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_start desc, id desc"

    name = fields.Char(
        string="Nº contrato", required=True, copy=False, readonly=True, default="/", tracking=True
    )
    active = fields.Boolean(default=True)
    state = fields.Selection(
        [
            ("draft", "Borrador"),
            ("active", "En vigor"),
            ("to_renew", "Por vencer"),
            ("expired", "Finalizado"),
            ("cancel", "De baja"),
        ],
        string="Estado",
        default="draft",
        required=True,
        copy=False,
        tracking=True,
    )
    company_id = fields.Many2one(
        "res.company", string="Compañía", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        "res.currency",
        string="Moneda",
        required=True,
        default=lambda self: self.env.company.currency_id,
        tracking=True,
    )
    partner_id = fields.Many2one(
        "res.partner", string="Cliente", required=True, tracking=True, index=True
    )
    user_id = fields.Many2one(
        "res.users",
        string="Comercial",
        default=lambda self: self.env.user,
        domain=[("share", "=", False)],
        tracking=True,
    )
    contract_type = fields.Selection(
        CONTRACT_TYPES, string="Tipología", default="arrendamiento", tracking=True
    )
    expediente = fields.Char(string="Expediente", tracking=True)
    sale_order_id = fields.Many2one("sale.order", string="Pedido de venta", copy=False)
    opportunity_id = fields.Many2one("crm.lead", string="Oportunidad", copy=False)

    date_start = fields.Date(
        string="Fecha de inicio", required=True, default=fields.Date.context_today, tracking=True
    )
    duration_months = fields.Integer(string="Duración (meses)", default=12, tracking=True)
    date_end = fields.Date(
        string="Fecha de fin",
        compute="_compute_date_end",
        store=True,
        readonly=False,
        copy=False,
        tracking=True,
        help="Último día del contrato. Se calcula con la fecha de inicio y la duración, "
        "pero se puede cambiar a mano.",
    )
    days_to_end = fields.Integer(string="Días para el fin", compute="_compute_days_to_end")

    periodicity = fields.Selection(
        PERIODICITY, string="Periodicidad", default="1", required=True, tracking=True
    )
    invoice_timing = fields.Selection(
        [
            ("pre", "Por adelantado (al inicio de cada periodo)"),
            ("post", "Vencido (al final de cada periodo)"),
        ],
        string="Momento de facturar",
        default="pre",
        required=True,
    )
    next_period_start = fields.Date(
        string="Próximo periodo desde",
        copy=False,
        tracking=True,
        help="Primer día del siguiente periodo pendiente de facturar.",
    )
    next_invoice_date = fields.Date(
        string="Próxima factura",
        compute="_compute_next_invoice_date",
        store=True,
        help="Fecha en la que toca emitir la factura del siguiente periodo. "
        "Vacía si ya están facturados todos los periodos.",
    )
    auto_invoice = fields.Boolean(
        string="Facturar automáticamente",
        default=True,
        help="Cada día se crean las facturas de los periodos que ya toca facturar.",
    )
    auto_post = fields.Boolean(
        string="Validar facturas automáticamente",
        default=False,
        help="Si no se marca, las facturas se crean en borrador para que "
        "administración las revise antes de validarlas.",
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Diario de ventas",
        domain="[('type', '=', 'sale'), ('company_id', 'in', [company_id, False])]",
        default=lambda self: self.env["account.journal"].search(
            [("type", "=", "sale"), ("company_id", "=", self.env.company.id)], limit=1
        ),
    )
    payment_term_id = fields.Many2one("account.payment.term", string="Condiciones de pago")
    fiscal_position_id = fields.Many2one("account.fiscal.position", string="Posición fiscal")

    line_ids = fields.One2many("solfix.contract.line", "contract_id", string="Cuotas", copy=True)
    amount_monthly = fields.Monetary(
        string="Cuota mensual", compute="_compute_amounts", store=True, tracking=True
    )
    amount_period = fields.Monetary(
        string="Importe por periodo", compute="_compute_amounts", store=True
    )
    amount_total = fields.Monetary(
        string="Importe total del contrato", compute="_compute_amounts", store=True
    )

    invoice_ids = fields.One2many("account.move", "solfix_contract_id", string="Facturas")
    invoice_count = fields.Integer(compute="_compute_invoice_stats", string="Nº facturas")
    amount_invoiced = fields.Monetary(
        compute="_compute_invoice_stats", string="Facturado (sin impuestos)"
    )

    # Avisos de fin
    notice_days_1 = fields.Integer(string="Primer aviso (días antes del fin)", default=90)
    notice_days_2 = fields.Integer(string="Segundo aviso (días antes del fin)", default=30)
    notice_1_done = fields.Boolean(string="Primer aviso enviado", copy=False)
    notice_2_done = fields.Boolean(string="Segundo aviso enviado", copy=False)

    # Baja y renovación
    date_cancel = fields.Date(string="Fecha de baja", copy=False, tracking=True)
    cancel_reason = fields.Text(string="Motivo de la baja", copy=False)
    previous_contract_id = fields.Many2one(
        "solfix.contract", string="Contrato anterior", copy=False, readonly=True
    )
    renewal_contract_id = fields.Many2one(
        "solfix.contract", string="Renovado con", copy=False, readonly=True
    )
    note = fields.Html(string="Notas")


    @api.depends("date_start", "duration_months")
    def _compute_date_end(self):
        for contract in self:
            if contract.date_start and contract.duration_months > 0:
                contract.date_end = (
                    contract.date_start
                    + relativedelta(months=contract.duration_months)
                    - relativedelta(days=1)
                )
            else:
                contract.date_end = False

    def _compute_days_to_end(self):
        today = fields.Date.context_today(self)
        for contract in self:
            end = contract._effective_end()
            contract.days_to_end = (end - today).days if end else 0

    @api.depends(
        "state", "next_period_start", "periodicity", "invoice_timing", "date_end", "date_cancel"
    )
    def _compute_next_invoice_date(self):
        for contract in self:
            start = contract.next_period_start
            end = contract._effective_end()
            if contract.state not in ("active", "to_renew") or not start or not end or start > end:
                contract.next_invoice_date = False
            elif contract.invoice_timing == "pre":
                contract.next_invoice_date = start
            else:
                contract.next_invoice_date = contract._period_end(start)

    @api.depends(
        "line_ids.price_subtotal", "periodicity", "duration_months"
    )
    def _compute_amounts(self):
        for contract in self:
            monthly = sum(contract.line_ids.mapped("price_subtotal"))
            contract.amount_monthly = monthly
            contract.amount_period = monthly * int(contract.periodicity or 1)
            contract.amount_total = monthly * (contract.duration_months or 0)

    def _compute_invoice_stats(self):
        for contract in self:
            invoices = contract.invoice_ids.filtered(lambda m: m.state != "cancel")
            contract.invoice_count = len(contract.invoice_ids)
            contract.amount_invoiced = sum(
                inv.amount_untaxed * (-1 if inv.move_type == "out_refund" else 1)
                for inv in invoices
            )

    # ------------------------------------------------------------------ helpers

    def _effective_end(self):
        self.ensure_one()
        ends = [d for d in (self.date_end, self.date_cancel) if d]
        return min(ends) if ends else False

    def _period_end(self, period_start):
        self.ensure_one()
        end = period_start + relativedelta(months=int(self.periodicity)) - relativedelta(days=1)
        effective_end = self._effective_end()
        return min(end, effective_end) if effective_end else end

    @staticmethod
    def _months_between(date_from, date_to):
        """Meses (con decimales) que cubre el periodo date_from..date_to, ambos incluidos."""
        delta = relativedelta(date_to + relativedelta(days=1), date_from)
        months = delta.years * 12 + delta.months
        if delta.days:
            months += delta.days / 30.0
        return round(months, 4)

    # ------------------------------------------------------------------ ORM

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                company = self.env["res.company"].browse(vals.get("company_id")) or self.env.company
                vals["name"] = self.env["ir.sequence"].with_company(company).next_by_code(
                    "solfix.contract"
                ) or "/"
        return super().create(vals_list)

    def unlink(self):
        if any(c.state != "draft" for c in self):
            raise UserError(self.env._("Solo se pueden eliminar contratos en borrador."))
        return super().unlink()

    @api.onchange("partner_id")
    def _onchange_partner_id(self):
        for contract in self:
            partner = contract.partner_id.commercial_partner_id
            if partner.property_payment_term_id:
                contract.payment_term_id = partner.property_payment_term_id
            contract.fiscal_position_id = self.env["account.fiscal.position"].with_company(
                contract.company_id
            )._get_fiscal_position(contract.partner_id)

    # ------------------------------------------------------------------ acciones

    def action_activate(self):
        for contract in self:
            if not contract.line_ids:
                raise UserError(
                    self.env._("El contrato %s no tiene cuotas.", contract.name)
                )
            if not contract.date_end:
                raise UserError(
                    self.env._("Indica la duración o la fecha de fin del contrato %s.", contract.name)
                )
            contract.write(
                {
                    "state": "active",
                    "next_period_start": contract.next_period_start or contract.date_start,
                }
            )
            contract._check_notices()

    def action_draft(self):
        self.write({"state": "draft"})

    def action_create_invoice(self):
        """Factura a mano el siguiente periodo pendiente, aunque aún no haya llegado su fecha."""
        invoices = self.env["account.move"]
        for contract in self:
            if contract.state not in ("active", "to_renew"):
                raise UserError(
                    self.env._("El contrato %s no está en vigor.", contract.name)
                )
            if not contract.next_invoice_date:
                raise UserError(
                    self.env._("El contrato %s ya tiene facturados todos sus periodos.", contract.name)
                )
            invoices |= contract._create_next_invoice()
        return self._action_open_invoices(invoices)

    def action_view_invoices(self):
        self.ensure_one()
        return self._action_open_invoices(self.invoice_ids)

    def _action_open_invoices(self, invoices):
        action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_out_invoice_type")
        if len(invoices) == 1:
            action.update(
                {
                    "views": [(self.env.ref("account.view_move_form").id, "form")],
                    "res_id": invoices.id,
                }
            )
        else:
            action["domain"] = [("id", "in", invoices.ids)]
        action["context"] = {"default_move_type": "out_invoice"}
        return action

    def _action_open_list(self, name):
        action = {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "solfix.contract",
            "view_mode": "list,form",
            "domain": [("id", "in", self.ids)],
        }
        if len(self) == 1:
            action.update({"view_mode": "form", "res_id": self.id})
        return action

    def action_renew(self):
        self.ensure_one()
        if self.renewal_contract_id:
            raise UserError(self.env._("Este contrato ya se renovó con %s.", self.renewal_contract_id.name))
        end = self._effective_end()
        new = self.copy(
            {
                "date_start": end + relativedelta(days=1),
                "previous_contract_id": self.id,
                "sale_order_id": self.sale_order_id.id,
                "opportunity_id": self.opportunity_id.id,
            }
        )
        self.renewal_contract_id = new
        self.message_post(body=self.env._("Renovado con el contrato %s.", new.name))
        return {
            "type": "ir.actions.act_window",
            "res_model": "solfix.contract",
            "res_id": new.id,
            "view_mode": "form",
        }

    def action_open_cancel_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Dar de baja"),
            "res_model": "solfix.contract.cancel",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id},
        }

    def _do_cancel(self, date_cancel, reason):
        today = fields.Date.context_today(self)
        for contract in self:
            vals = {"date_cancel": date_cancel, "cancel_reason": reason}
            if date_cancel <= today:
                vals["state"] = "cancel"
            contract.write(vals)
            contract.message_post(
                body=self.env._(
                    "Baja con fecha %(date)s. Motivo: %(reason)s",
                    date=fields.Date.to_string(date_cancel),
                    reason=reason or "-",
                )
            )

    # ------------------------------------------------------------------ facturación

    def _prepare_invoice_vals(self, period_start, period_end):
        self.ensure_one()
        months = self._months_between(period_start, period_end)
        period_txt = self.env._(
            "Periodo %(start)s - %(end)s",
            start=period_start.strftime("%d/%m/%Y"),
            end=period_end.strftime("%d/%m/%Y"),
        )
        invoice_date = period_start if self.invoice_timing == "pre" else period_end
        lines = []
        for line in self.line_ids:
            lines.append(
                fields.Command.create(
                    {
                        "product_id": line.product_id.id,
                        "name": "%s\n%s" % (line.name, period_txt),
                        "quantity": line.quantity,
                        "price_unit": line.currency_id.round(line.price_unit * months),
                        "discount": line.discount,
                        "tax_ids": [fields.Command.set(line.tax_ids.ids)],
                    }
                )
            )
        return {
            "move_type": "out_invoice",
            "partner_id": self.partner_id.id,
            "company_id": self.company_id.id,
            "currency_id": self.currency_id.id,
            "journal_id": self.journal_id.id,
            "invoice_date": invoice_date,
            "invoice_payment_term_id": self.payment_term_id.id,
            "fiscal_position_id": self.fiscal_position_id.id,
            "invoice_user_id": self.user_id.id,
            "invoice_origin": self.name,
            "ref": "%s · %s" % (self.name, period_txt),
            "solfix_contract_id": self.id,
            "invoice_line_ids": lines,
        }

    def _create_next_invoice(self):
        self.ensure_one()
        period_start = self.next_period_start
        period_end = self._period_end(period_start)
        vals = self._prepare_invoice_vals(period_start, period_end)
        invoice = (
            self.env["account.move"]
            .with_company(self.company_id)
            .with_context(default_move_type="out_invoice")
            .create(vals)
        )
        self.next_period_start = period_end + relativedelta(days=1)
        if self.auto_post:
            invoice.action_post()
        return invoice

    # ------------------------------------------------------------------ avisos y estados

    def _check_notices(self):
        today = fields.Date.context_today(self)
        todo = self.env.ref("mail.mail_activity_data_todo", raise_if_not_found=False)
        for contract in self.filtered(lambda c: c.state in ("active", "to_renew")):
            end = contract._effective_end()
            if not end:
                continue
            days_left = (end - today).days
            for number, days, flag in (
                (1, contract.notice_days_1, "notice_1_done"),
                (2, contract.notice_days_2, "notice_2_done"),
            ):
                if days and days_left <= days and not contract[flag]:
                    summary = self.env._(
                        "Aviso %(n)s: el contrato %(name)s termina el %(date)s",
                        n=number,
                        name=contract.name,
                        date=end.strftime("%d/%m/%Y"),
                    )
                    if todo:
                        contract.activity_schedule(
                            act_type_xmlid="mail.mail_activity_data_todo",
                            date_deadline=today,
                            summary=summary,
                            note=self.env._(
                                "Contactar con el cliente para renovar el contrato o tramitar la baja."
                            ),
                            user_id=(contract.user_id or self.env.user).id,
                        )
                    contract[flag] = True
            if contract.state == "active" and contract.notice_1_done:
                contract.state = "to_renew"

    def _update_finished(self):
        today = fields.Date.context_today(self)
        for contract in self.filtered(lambda c: c.state in ("active", "to_renew")):
            if contract.date_cancel and contract.date_cancel <= today:
                contract.state = "cancel"
            elif contract.date_end and contract.date_end < today and not contract.next_invoice_date:
                contract.state = "expired"

    @api.model
    def _cron_process_contracts(self):
        today = fields.Date.context_today(self)
        contracts = self.search([("state", "in", ("active", "to_renew"))])
        for contract in contracts.filtered("auto_invoice"):
            count = 0
            while (
                contract.next_invoice_date
                and contract.next_invoice_date <= today
                and count < MAX_CATCH_UP
            ):
                contract._create_next_invoice()
                count += 1
        contracts._check_notices()
        contracts._update_finished()
