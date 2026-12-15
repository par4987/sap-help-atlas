Explain SAP Dispute Management (FIN-FSCM-DM) end to end, using the FSCM, FI and billing
libraries in context.

Cover:
1. what a dispute case is, its attributes and amount fields (original/current disputed amount,
   currency, customer-disputed amount);
2. how a dispute case is created: from Accounts Receivable, from bank statement postprocessing,
   from Biller Direct, from Collections Management, and directly in dispute case processing;
3. the object nodes of a case: disputed, resolved, items assigned during clearing, other
   objects, customer-disputed objects - and what process integration means for each;
4. the process integration with AR: which FI transactions update the case, and what happens on
   clearing, reversal and write-off;
5. resolution and closure: statuses, write-off, correspondence (PPF actions);
6. how it links to Collections Management and Credit Management;
7. the transactions and apps involved (UDM_DISPUTE and any others documented).

Cite topic title and version for every claim. Where the libraries do not document something,
say so explicitly instead of filling the gap with general SAP knowledge.

Finish with a compact table: step | module | object | transaction/app | status.
