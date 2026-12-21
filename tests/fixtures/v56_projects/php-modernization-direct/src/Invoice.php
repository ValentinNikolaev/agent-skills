<?php
declare(strict_types=1);

namespace Example;

final class Invoice
{
    public function __construct(
        public readonly string $customer,
        public readonly int $cents,
    ) {}

    public function toArray(): array
    {
        return ['customer' => $this->customer, 'cents' => $this->cents];
    }

    public function label(string $prefix = null): string
    {
        return ($prefix === null ? '' : $prefix . ': ') . $this->customer;
    }
}
