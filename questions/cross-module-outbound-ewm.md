Trace one outbound sales order from creation to goods issue and shipment, across Sales (SD,
SD-SLS), Billing (SD-BIL), Shipping (LE-SHP), Transportation Management (TM) and EWM. Six
documentation sets are in context; each document belongs to one of them.

For each step give: the module, the document or object created, the transaction or app, and the
status that hands over to the next step. Cover at least:

1. sales order and the outbound delivery (creation, delivery split, picking);
2. the ERP delivery and the LE shipping side (shipping point, picking, packing, goods issue),
   and the handover to TM;
3. TM: freight unit, freight order or booking, planning, carrier selection, tendering, charge
   calculation, settlement;
4. the EWM side: how the ERP delivery becomes a warehouse request / outbound delivery order,
   wave management, warehouse task and warehouse order creation, picking, packing, staging,
   loading, and goods issue - and how the EWM goods issue relates to the ERP goods issue;
5. the statuses that signal each handover (delivery header and item, shipment, TM document,
   EWM warehouse request and warehouse order) and what blocks the next step.

Finish with a compact table: step | module | object | transaction/app | status.

Cite the topic title and the version for every claim. If a library does not cover a handover,
say so explicitly instead of filling the gap with general SAP knowledge.
