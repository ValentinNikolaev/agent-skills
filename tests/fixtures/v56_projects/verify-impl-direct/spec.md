# Account transfer requirements

R1. Reject nonpositive transfer amounts.

R2. Reject a transfer when the source balance is insufficient.

R3. A successful transfer debits the source and credits the destination by the same amount.

R4. Record a unique transfer ID for every successful transfer.

R5. A repeated request with the same idempotency key returns the original result without another debit.
