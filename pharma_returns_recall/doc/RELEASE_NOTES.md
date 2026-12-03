## Module <pharma_returns_recall>

#### 25.11.2026
#### Version 20.0.1.0.0
##### ADD
- Initial Commit for Pharmaceutical ERP — Delivery, Returns & Recall (Stage 4)


#### 02.12.2026
#### Version 20.0.1.4.0
##### UPDT
- Complaint/recall cause: Expired removed (Manufacturing Defect, Transportation Issue, Other remain); existing Expired records become Other.
- Recall Depth / Level field removed.
- Recall Destination Location: proposed from the cause and the settings (Manufacturing Defect Location, Recalled Products Location, warehouse Disposal), changeable by QA until the stock moves.
- Retention check is a CoA check: the batch CoA parameters are loaded on withdrawal, QA enters the re-test values, Confirm CoA Check decides the verdict (any failed parameter = Genuine).
##### FIX
- Recall/complaint stock of a recalled batch reserved on open deliveries was silently left in place; it is now unreserved and moved. A recall that moves nothing says so in the chatter.


#### 02.12.2026
#### Version 20.0.1.5.0
##### UPDT
- Recall stages: Draft, Under Evaluation (manufacturing defect: reserve sample CoA check), Initiated, Recovery, QA Decision, Closed; end stages Not Required (CoA check passed) and Cancelled. Old stages are migrated.
- Buttons follow the stage: Start Evaluation, Initiate Recall (runs the CoA check), Notify Customers, Start Recovery, Recall, Open Deviation, Close Recall, Cancel.
- Recover Stock checkbox under the recall reason shows the recovered quantities (manufacturing defect: after the CoA check confirms it).
- Recall holds the recovered stock (plus our own stock for a manufacturing defect) in the recall location, checks it is all there and opens the recall deviation. Closing the deviation as Release returns the stock to its storage-class location and releases the batch; Reject sends it to Disposal (batch rejected, except for a transportation issue).
- Goods returned by return transfers are recorded as returned on the customer line and are not taken from the customer twice.


#### 02.12.2026
#### Version 20.0.1.10.0
##### UPDT
- Sales return deviation Reject moves the returned stock still in quarantine to the warehouse Disposal location (decision "Moved to Disposal"); the batch itself is not rejected. Existing "Destroyed" returns become "Moved to Disposal".
- A return of a recalled batch recorded on a recall opens no sales return deviation and cannot be restocked: the recall's QA decision handles it.
##### REM
- QA: Destroy button and scrapping of returned stock.
- Overdue-complaint escalation cron and the complaints email alias (incoming emails no longer create complaints).

#### Version 20.0.1.9.0
##### UPDT
- Complaint: picking a delivery (or batch) already recalled with its stock sent to disposal (recall closed with Reject; a released or not-genuine recall does not count) shows an "Already recalled" alert and clears it; saving a complaint on it is refused. Delivered Quantity is the quantity delivered on the delivery order.
##### REM
- Manufacturing Defect Location setting: every recall uses the Recalled Products Location.

#### Version 20.0.1.8.0
##### UPDT
- Complaint: the complained quantity is checked on save against the quantity of the product (batch) delivered on the delivery order, shown beside it as Delivered Quantity.
- Complaint: the transport damage photo is shown as a small thumbnail (click to zoom).

#### Version 20.0.1.7.0
##### ADD
- Recall form: Stock Moves smart button (move lines of every recall transfer). Validated customer returns of the recalled batches are linked to the recall and counted in Transfers and Stock Moves.

#### Version 20.0.1.6.0
##### UPDT
- Complaint cause: Transportation Issue or Other only, required; Other shows a customer-specific cause (one line). The manufacturing-defect reserve sample / CoA check is done on the recall only. Existing defect complaints become Other ("Manufacturing defect").
- Recall cause is required; Other shows a required Specific Cause.
- Build Customer Distribution button removed: Initiate Recall builds the customer list from the delivery history (adding customers missing from it).
