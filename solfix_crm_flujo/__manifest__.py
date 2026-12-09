{
    "name": "Solfix - Flujo de revisión en CRM",
    "summary": "Flujo de oportunidades con etapas de revisión, aprobación y rechazo, "
    "clasificación por línea, tipología y producto, replanteo, estado comercial, "
    "datos de contrato e instalación, y enlace con las órdenes de instalación",
    "version": "20.0.2.0.0",
    "category": "Sales/CRM",
    "author": "Solfix FM",
    "license": "LGPL-3",
    "depends": ["crm", "sale_crm", "fieldservice_sale"],
    "data": [
        "security/ir.access.csv",
        "data/crm_flujo_data.xml",
        "views/crm_stage_views.xml",
        "views/crm_lead_views.xml",
    ],
    "installable": True,
    "application": False,
}
