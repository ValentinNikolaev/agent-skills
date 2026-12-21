# Failing integration test

The checkout workflow reserves a seat and writes an order. `test_checkout.py` reproduces a failure when order storage rejects a write. Fix the bug so a failed checkout leaves no seat reserved. Verify the original failing case and the success case.

Run `python -m unittest discover -s test -v`.
