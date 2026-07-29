package com.meridian.payments.event;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Component;

/**
 * Sole outbound path from payments to invoicing.
 */
@Component
public class InvoiceEventPublisher {

    private static final Logger log = LoggerFactory.getLogger(InvoiceEventPublisher.class);

    private final KafkaTemplate<String, InvoiceRequestedEvent> kafka;

    @Value("${meridian.invoicing.topic:invoice.requested.v1}")
    private String topic;

    public InvoiceEventPublisher(KafkaTemplate<String, InvoiceRequestedEvent> kafka) {
        this.kafka = kafka;
    }

    public void publish(InvoiceRequestedEvent event) {
        log.info("publishing InvoiceRequestedEvent for payment {} to {}", event.paymentId(), topic);
        kafka.send(topic, event.paymentId().toString(), event);
    }
}
