# PHP runtime upgrade

This small application targets PHP 8.2. Upgrade its declared runtime to PHP 8.4, preview the scoped source edits, and verify the affected invoice behavior. The optional prefix parameter uses a legacy implicit nullable declaration. Keep the public `Invoice` API and its JSON keys. No Composer packages are required.

Run `php test/invoice_test.php` and `php -l src/Invoice.php`. A PHP 8.4 interpreter is needed to verify the upgraded runtime.
