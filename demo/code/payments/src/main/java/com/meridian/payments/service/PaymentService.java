package com.meridian.payments.service;

import com.meridian.payments.domain.Payment;
import com.meridian.payments.domain.PaymentStatus;
import com.meridian.payments.event.InvoiceEventPublisher;
import com.meridian.payments.event.InvoiceRequestedEvent;
import com.meridian.payments.repository.PaymentRepository;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Instant;
import java.util.Optional;
import java.util.UUID;

/**
 * Core payment lifecycle. Once a payment is captured we do not call the
 * invoicing service directly; we publish an InvoiceRequestedEvent and let
 * invoicing catch up in its own time. This keeps capture latency off the
 * invoicing service's availability.
 */
@Service
public class PaymentService {

    private static final Logger log = LoggerFactory.getLogger(PaymentService.class);

    private final PaymentRepository payments;
    private final InvoiceEventPublisher invoiceEvents;

    public PaymentService(PaymentRepository payments, InvoiceEventPublisher invoiceEvents) {
        this.payments = payments;
        this.invoiceEvents = invoiceEvents;
    }

    @Transactional
    public Payment authorise(UUID orderId, long amountMinor, String currency) {
        Payment payment = new Payment(UUID.randomUUID(), orderId, amountMinor, currency);
        payment.setStatus(PaymentStatus.AUTHORISED);
        payment.setAuthorisedAt(Instant.now());
        return payments.save(payment);
    }

    @Transactional
    public Payment capture(UUID paymentId) {
        Payment payment = payments.findById(paymentId)
                .orElseThrow(() -> new IllegalArgumentException("unknown payment " + paymentId));

        if (payment.getStatus() != PaymentStatus.AUTHORISED) {
            log.warn("refusing to capture payment {} in status {}", paymentId, payment.getStatus());
            payment.setStatus(PaymentStatus.CAPTURE_FAILED);
            return payments.save(payment);
        }

        payment.setStatus(PaymentStatus.CAPTURED);
        payment.setCapturedAt(Instant.now());
        Payment saved = payments.save(payment);

        invoiceEvents.publish(new InvoiceRequestedEvent(
                saved.getId(),
                saved.getOrderId(),
                saved.getAmountMinor(),
                saved.getCurrency(),
                saved.getCapturedAt()));

        return saved;
    }

    public Optional<Payment> find(UUID paymentId) {
        return payments.findById(paymentId);
    }
}
