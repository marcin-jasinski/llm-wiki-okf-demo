package com.meridian.invoicing.messaging;

import com.meridian.invoicing.service.InvoiceService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.messaging.handler.annotation.Payload;
import org.springframework.stereotype.Component;

/**
 * The only way an invoice comes into existence.
 */
@Component
public class InvoiceRequestedListener {

    private static final Logger log = LoggerFactory.getLogger(InvoiceRequestedListener.class);

    private final InvoiceService invoices;

    public InvoiceRequestedListener(InvoiceService invoices) {
        this.invoices = invoices;
    }

    @KafkaListener(topics = "${meridian.invoicing.topic:invoice.requested.v1}",
                   groupId = "invoicing")
    public void onInvoiceRequested(@Payload InvoiceRequestedMessage message) {
        log.info("invoice requested for payment {}", message.paymentId());
        invoices.createFromPayment(
                message.paymentId(),
                message.orderId(),
                message.amountMinor(),
                message.currency());
    }
}
