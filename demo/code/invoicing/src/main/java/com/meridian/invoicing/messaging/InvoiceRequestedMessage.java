package com.meridian.invoicing.messaging;

import java.time.Instant;
import java.util.UUID;

public record InvoiceRequestedMessage(
        UUID paymentId,
        UUID orderId,
        long amountMinor,
        String currency,
        Instant capturedAt) {
}
