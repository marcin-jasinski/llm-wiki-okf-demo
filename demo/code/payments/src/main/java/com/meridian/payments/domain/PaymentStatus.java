package com.meridian.payments.domain;

public enum PaymentStatus {
    PENDING,
    AUTHORISED,
    CAPTURED,
    CAPTURE_FAILED,
    REFUNDED
}
