package com.meridian.payments.event;

import java.time.Instant;
import java.util.UUID;

public record InvoiceRequestedEvent(
        UUID paymentId,
        UUID orderId,
        long amountMinor,
        String currency,
        Instant capturedAt) {
}
