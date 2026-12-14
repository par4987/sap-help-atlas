Trace one outbound sales order from creation to goods issue and shipment, across Sales (SD),
Logistics Execution (LE) and Transportation Management (TM). Three separate documentation sets
are in context; each document belongs to one of them.

For each step give: the module, the document or object created, the transaction or app, and the
status that hands over to the next step. Cover at least:

1. sales order and the outbound delivery (creation, delivery split, picking);
2. shipment / transportation unit / shipment cost documents in LE, and the handover to TM;
3. what TM does with it: freight unit, freight order or booking, planning, carrier selection,
   execution, charge calculation, settlement;
4. goods issue and the post goods issue status, plus loading and packing if documented;
5. which statuses (delivery header/item, shipment, TM document) signal the handover at each
   boundary, and what blocks the next step.

Finish with a compact table: step | module | object | transaction/app | status.

Cite the topic title and the version for every claim. If the three libraries document the
integration differently, or one module's documentation does not cover the handover at all, say
so explicitly instead of filling the gap with general SAP knowledge.
