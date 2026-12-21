<?php
declare(strict_types=1);

require __DIR__ . '/../src/Invoice.php';

$invoice = new Example\Invoice('Ada', 1250);
if (json_encode($invoice->toArray()) !== '{"customer":"Ada","cents":1250}') {
    throw new RuntimeException('Invoice output changed');
}
if ($invoice->label() !== 'Ada' || $invoice->label('Due') !== 'Due: Ada') {
    throw new RuntimeException('Invoice label changed');
}
echo "Invoice behavior passed\n";
