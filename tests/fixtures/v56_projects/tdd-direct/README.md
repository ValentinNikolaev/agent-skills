# Test-first validation rule

`validate_signup` currently checks username and email. Add the new rule: `age` must be an integer from 18 through 120, excluding booleans. Return `age_invalid` for a bad age. Keep existing error precedence for username and email. First show a failing assertion for the new rule, then make it pass.

Run `python -m unittest discover -s test -v`.
