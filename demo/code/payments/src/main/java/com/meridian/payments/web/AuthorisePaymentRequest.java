package com.meridian.payments.web;

import java.util.UUID;

public record AuthorisePaymentRequest(UUID orderId, long amountMinor, String currency) {
}
