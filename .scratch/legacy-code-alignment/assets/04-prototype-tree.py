"""Generate a representative Payments+Invoicing Spring tree to measure the
existing primitives against. Throwaway — measurement material for ticket 01."""
from pathlib import Path
import sys

ROOT = Path(sys.argv[1])

F = {}

F["payments/pom.xml"] = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <parent>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-parent</artifactId>
    <version>3.2.4</version>
  </parent>
  <groupId>com.meridian</groupId>
  <artifactId>payments</artifactId>
  <version>2.4.1</version>
  <dependencies>
    <dependency>
      <groupId>org.springframework.boot</groupId>
      <artifactId>spring-boot-starter-web</artifactId>
    </dependency>
    <dependency>
      <groupId>org.springframework.kafka</groupId>
      <artifactId>spring-kafka</artifactId>
    </dependency>
  </dependencies>
</project>
"""

F["payments/src/main/java/com/meridian/payments/PaymentsApplication.java"] = """package com.meridian.payments;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.kafka.annotation.EnableKafka;

@SpringBootApplication
@EnableKafka
public class PaymentsApplication {

    public static void main(String[] args) {
        SpringApplication.run(PaymentsApplication.class, args);
    }
}
"""

F["payments/src/main/java/com/meridian/payments/web/PaymentController.java"] = """package com.meridian.payments.web;

import com.meridian.payments.domain.Payment;
import com.meridian.payments.domain.PaymentStatus;
import com.meridian.payments.service.PaymentService;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.UUID;

/**
 * Public payment intake API. Note that invoice creation is NOT exposed here --
 * it happens asynchronously downstream once a payment is authorised.
 */
@RestController
@RequestMapping("/api/v2/payments")
public class PaymentController {

    private static final Logger log = LoggerFactory.getLogger(PaymentController.class);

    private final PaymentService paymentService;

    public PaymentController(PaymentService paymentService) {
        this.paymentService = paymentService;
    }

    @PostMapping
    public ResponseEntity<Payment> authorise(@RequestBody AuthorisePaymentRequest request) {
        log.info("authorising payment for order {}", request.orderId());
        Payment payment = paymentService.authorise(
                request.orderId(), request.amountMinor(), request.currency());
        return ResponseEntity.status(HttpStatus.CREATED).body(payment);
    }

    @GetMapping("/{paymentId}")
    public ResponseEntity<Payment> get(@PathVariable UUID paymentId) {
        return paymentService.find(paymentId)
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.notFound().build());
    }

    @PostMapping("/{paymentId}/capture")
    public ResponseEntity<Payment> capture(@PathVariable UUID paymentId) {
        Payment captured = paymentService.capture(paymentId);
        if (captured.getStatus() == PaymentStatus.CAPTURE_FAILED) {
            return ResponseEntity.unprocessableEntity().body(captured);
        }
        return ResponseEntity.ok(captured);
    }
}
"""

F["payments/src/main/java/com/meridian/payments/web/AuthorisePaymentRequest.java"] = """package com.meridian.payments.web;

import java.util.UUID;

public record AuthorisePaymentRequest(UUID orderId, long amountMinor, String currency) {
}
"""

F["payments/src/main/java/com/meridian/payments/service/PaymentService.java"] = """package com.meridian.payments.service;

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
"""

F["payments/src/main/java/com/meridian/payments/event/InvoiceEventPublisher.java"] = """package com.meridian.payments.event;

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
"""

F["payments/src/main/java/com/meridian/payments/event/InvoiceRequestedEvent.java"] = """package com.meridian.payments.event;

import java.time.Instant;
import java.util.UUID;

public record InvoiceRequestedEvent(
        UUID paymentId,
        UUID orderId,
        long amountMinor,
        String currency,
        Instant capturedAt) {
}
"""

F["payments/src/main/java/com/meridian/payments/legacy/InvoiceRestClient.java"] = """package com.meridian.payments.legacy;

import com.meridian.payments.domain.Payment;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.web.client.RestTemplate;

/**
 * @deprecated Synchronous invoicing call, retired in the 2.0 migration
 * (see MERIDIAN-3312). Left in place only because the batch reconciliation
 * job in ops-tooling still links against this jar. Nothing in the payment
 * capture path calls this any more -- see PaymentService#capture.
 */
@Deprecated(since = "2.0", forRemoval = true)
public class InvoiceRestClient {

    private static final Logger log = LoggerFactory.getLogger(InvoiceRestClient.class);

    private static final String INVOICE_ENDPOINT = "/api/v1/invoices";

    private final RestTemplate restTemplate;
    private final String invoicingBaseUrl;

    public InvoiceRestClient(RestTemplate restTemplate, String invoicingBaseUrl) {
        this.restTemplate = restTemplate;
        this.invoicingBaseUrl = invoicingBaseUrl;
    }

    @Deprecated
    public String createInvoice(Payment payment) {
        log.warn("legacy synchronous invoice creation used for payment {}", payment.getId());
        return restTemplate.postForObject(
                invoicingBaseUrl + INVOICE_ENDPOINT, payment, String.class);
    }
}
"""

F["payments/src/main/java/com/meridian/payments/domain/Payment.java"] = """package com.meridian.payments.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "payments")
public class Payment {

    @Id
    private UUID id;

    @Column(name = "order_id", nullable = false)
    private UUID orderId;

    @Column(name = "amount_minor", nullable = false)
    private long amountMinor;

    @Column(name = "currency", length = 3, nullable = false)
    private String currency;

    @Enumerated(EnumType.STRING)
    @Column(name = "status", nullable = false)
    private PaymentStatus status;

    @Column(name = "authorised_at")
    private Instant authorisedAt;

    @Column(name = "captured_at")
    private Instant capturedAt;

    protected Payment() {
    }

    public Payment(UUID id, UUID orderId, long amountMinor, String currency) {
        this.id = id;
        this.orderId = orderId;
        this.amountMinor = amountMinor;
        this.currency = currency;
        this.status = PaymentStatus.PENDING;
    }

    public UUID getId() {
        return id;
    }

    public UUID getOrderId() {
        return orderId;
    }

    public long getAmountMinor() {
        return amountMinor;
    }

    public String getCurrency() {
        return currency;
    }

    public PaymentStatus getStatus() {
        return status;
    }

    public void setStatus(PaymentStatus status) {
        this.status = status;
    }

    public Instant getAuthorisedAt() {
        return authorisedAt;
    }

    public void setAuthorisedAt(Instant authorisedAt) {
        this.authorisedAt = authorisedAt;
    }

    public Instant getCapturedAt() {
        return capturedAt;
    }

    public void setCapturedAt(Instant capturedAt) {
        this.capturedAt = capturedAt;
    }
}
"""

F["payments/src/main/java/com/meridian/payments/domain/PaymentStatus.java"] = """package com.meridian.payments.domain;

public enum PaymentStatus {
    PENDING,
    AUTHORISED,
    CAPTURED,
    CAPTURE_FAILED,
    REFUNDED
}
"""

F["payments/src/main/java/com/meridian/payments/repository/PaymentRepository.java"] = """package com.meridian.payments.repository;

import com.meridian.payments.domain.Payment;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;
import java.util.UUID;

public interface PaymentRepository extends JpaRepository<Payment, UUID> {

    Optional<Payment> findByOrderId(UUID orderId);
}
"""

F["payments/src/main/java/com/meridian/payments/config/KafkaProducerConfig.java"] = """package com.meridian.payments.config;

import com.meridian.payments.event.InvoiceRequestedEvent;
import org.apache.kafka.clients.producer.ProducerConfig;
import org.apache.kafka.common.serialization.StringSerializer;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.core.DefaultKafkaProducerFactory;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.kafka.core.ProducerFactory;
import org.springframework.kafka.support.serializer.JsonSerializer;

import java.util.HashMap;
import java.util.Map;

@Configuration
public class KafkaProducerConfig {

    @Value("${spring.kafka.bootstrap-servers}")
    private String bootstrapServers;

    @Bean
    public ProducerFactory<String, InvoiceRequestedEvent> invoiceProducerFactory() {
        Map<String, Object> props = new HashMap<>();
        props.put(ProducerConfig.BOOTSTRAP_SERVERS_CONFIG, bootstrapServers);
        props.put(ProducerConfig.KEY_SERIALIZER_CLASS_CONFIG, StringSerializer.class);
        props.put(ProducerConfig.VALUE_SERIALIZER_CLASS_CONFIG, JsonSerializer.class);
        props.put(ProducerConfig.ACKS_CONFIG, "all");
        return new DefaultKafkaProducerFactory<>(props);
    }

    @Bean
    public KafkaTemplate<String, InvoiceRequestedEvent> kafkaTemplate(
            ProducerFactory<String, InvoiceRequestedEvent> factory) {
        return new KafkaTemplate<>(factory);
    }
}
"""

F["payments/src/main/resources/application.yml"] = """spring:
  application:
    name: payments
  kafka:
    bootstrap-servers: kafka.internal.meridian:9092
  datasource:
    url: jdbc:postgresql://payments-db.internal.meridian:5432/payments

meridian:
  invoicing:
    topic: invoice.requested.v1
"""

F["payments/src/test/java/com/meridian/payments/service/PaymentServiceTest.java"] = """package com.meridian.payments.service;

import com.meridian.payments.domain.Payment;
import com.meridian.payments.domain.PaymentStatus;
import com.meridian.payments.event.InvoiceEventPublisher;
import com.meridian.payments.event.InvoiceRequestedEvent;
import com.meridian.payments.repository.PaymentRepository;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;

import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

class PaymentServiceTest {

    private final PaymentRepository payments = mock(PaymentRepository.class);
    private final InvoiceEventPublisher invoiceEvents = mock(InvoiceEventPublisher.class);
    private final PaymentService service = new PaymentService(payments, invoiceEvents);

    @Test
    void capturePublishesInvoiceRequestedEvent() {
        UUID paymentId = UUID.randomUUID();
        Payment payment = new Payment(paymentId, UUID.randomUUID(), 4200L, "GBP");
        payment.setStatus(PaymentStatus.AUTHORISED);
        when(payments.findById(paymentId)).thenReturn(Optional.of(payment));
        when(payments.save(any(Payment.class))).thenAnswer(i -> i.getArgument(0));

        service.capture(paymentId);

        ArgumentCaptor<InvoiceRequestedEvent> captor =
                ArgumentCaptor.forClass(InvoiceRequestedEvent.class);
        verify(invoiceEvents).publish(captor.capture());
        assertThat(captor.getValue().amountMinor()).isEqualTo(4200L);
    }
}
"""

F["invoicing/pom.xml"] = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <parent>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-parent</artifactId>
    <version>3.2.4</version>
  </parent>
  <groupId>com.meridian</groupId>
  <artifactId>invoicing</artifactId>
  <version>3.1.0</version>
</project>
"""

F["invoicing/src/main/java/com/meridian/invoicing/InvoicingApplication.java"] = """package com.meridian.invoicing;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class InvoicingApplication {

    public static void main(String[] args) {
        SpringApplication.run(InvoicingApplication.class, args);
    }
}
"""

F["invoicing/src/main/java/com/meridian/invoicing/web/InvoiceController.java"] = """package com.meridian.invoicing.web;

import com.meridian.invoicing.domain.Invoice;
import com.meridian.invoicing.service.InvoiceService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

/**
 * Read-only invoice API. Invoices are created by the Kafka listener, never
 * over HTTP -- there is deliberately no POST here.
 */
@RestController
@RequestMapping("/api/v2/invoices")
public class InvoiceController {

    private final InvoiceService invoices;

    public InvoiceController(InvoiceService invoices) {
        this.invoices = invoices;
    }

    @GetMapping("/{invoiceId}")
    public ResponseEntity<Invoice> get(@PathVariable UUID invoiceId) {
        return invoices.find(invoiceId)
                .map(ResponseEntity::ok)
                .orElseGet(() -> ResponseEntity.notFound().build());
    }

    @GetMapping
    public List<Invoice> byOrder(@RequestParam UUID orderId) {
        return invoices.findByOrder(orderId);
    }
}
"""

F["invoicing/src/main/java/com/meridian/invoicing/messaging/InvoiceRequestedListener.java"] = """package com.meridian.invoicing.messaging;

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
"""

F["invoicing/src/main/java/com/meridian/invoicing/messaging/InvoiceRequestedMessage.java"] = """package com.meridian.invoicing.messaging;

import java.time.Instant;
import java.util.UUID;

public record InvoiceRequestedMessage(
        UUID paymentId,
        UUID orderId,
        long amountMinor,
        String currency,
        Instant capturedAt) {
}
"""

F["invoicing/src/main/java/com/meridian/invoicing/service/InvoiceService.java"] = """package com.meridian.invoicing.service;

import com.meridian.invoicing.domain.Invoice;
import com.meridian.invoicing.domain.InvoiceLine;
import com.meridian.invoicing.repository.InvoiceRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

@Service
public class InvoiceService {

    private final InvoiceRepository invoices;

    public InvoiceService(InvoiceRepository invoices) {
        this.invoices = invoices;
    }

    @Transactional
    public Invoice createFromPayment(UUID paymentId, UUID orderId, long amountMinor, String currency) {
        Optional<Invoice> existing = invoices.findByPaymentId(paymentId);
        if (existing.isPresent()) {
            return existing.get();
        }
        Invoice invoice = new Invoice(UUID.randomUUID(), paymentId, orderId, currency);
        invoice.addLine(new InvoiceLine("Order " + orderId, amountMinor));
        return invoices.save(invoice);
    }

    public Optional<Invoice> find(UUID invoiceId) {
        return invoices.findById(invoiceId);
    }

    public List<Invoice> findByOrder(UUID orderId) {
        return invoices.findByOrderId(orderId);
    }
}
"""

F["invoicing/src/main/java/com/meridian/invoicing/domain/Invoice.java"] = """package com.meridian.invoicing.domain;

import jakarta.persistence.CascadeType;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.OneToMany;
import jakarta.persistence.Table;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

@Entity
@Table(name = "invoices")
public class Invoice {

    @Id
    private UUID id;

    @Column(name = "payment_id", nullable = false, unique = true)
    private UUID paymentId;

    @Column(name = "order_id", nullable = false)
    private UUID orderId;

    @Column(name = "currency", length = 3, nullable = false)
    private String currency;

    @Column(name = "issued_at", nullable = false)
    private Instant issuedAt = Instant.now();

    @OneToMany(cascade = CascadeType.ALL)
    private List<InvoiceLine> lines = new ArrayList<>();

    protected Invoice() {
    }

    public Invoice(UUID id, UUID paymentId, UUID orderId, String currency) {
        this.id = id;
        this.paymentId = paymentId;
        this.orderId = orderId;
        this.currency = currency;
    }

    public void addLine(InvoiceLine line) {
        lines.add(line);
    }

    public UUID getId() {
        return id;
    }

    public UUID getPaymentId() {
        return paymentId;
    }

    public UUID getOrderId() {
        return orderId;
    }

    public List<InvoiceLine> getLines() {
        return List.copyOf(lines);
    }

    public long totalMinor() {
        return lines.stream().mapToLong(InvoiceLine::getAmountMinor).sum();
    }
}
"""

F["invoicing/src/main/java/com/meridian/invoicing/domain/InvoiceLine.java"] = """package com.meridian.invoicing.domain;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

@Entity
@Table(name = "invoice_lines")
public class InvoiceLine {

    @Id
    @GeneratedValue
    private Long id;

    @Column(name = "description", nullable = false)
    private String description;

    @Column(name = "amount_minor", nullable = false)
    private long amountMinor;

    protected InvoiceLine() {
    }

    public InvoiceLine(String description, long amountMinor) {
        this.description = description;
        this.amountMinor = amountMinor;
    }

    public String getDescription() {
        return description;
    }

    public long getAmountMinor() {
        return amountMinor;
    }
}
"""

F["invoicing/src/main/java/com/meridian/invoicing/repository/InvoiceRepository.java"] = """package com.meridian.invoicing.repository;

import com.meridian.invoicing.domain.Invoice;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface InvoiceRepository extends JpaRepository<Invoice, UUID> {

    Optional<Invoice> findByPaymentId(UUID paymentId);

    List<Invoice> findByOrderId(UUID orderId);
}
"""

F["invoicing/src/main/java/com/meridian/invoicing/config/KafkaConsumerConfig.java"] = """package com.meridian.invoicing.config;

import com.meridian.invoicing.messaging.InvoiceRequestedMessage;
import org.apache.kafka.clients.consumer.ConsumerConfig;
import org.apache.kafka.common.serialization.StringDeserializer;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.kafka.config.ConcurrentKafkaListenerContainerFactory;
import org.springframework.kafka.core.ConsumerFactory;
import org.springframework.kafka.core.DefaultKafkaConsumerFactory;
import org.springframework.kafka.support.serializer.JsonDeserializer;

import java.util.HashMap;
import java.util.Map;

@Configuration
public class KafkaConsumerConfig {

    @Value("${spring.kafka.bootstrap-servers}")
    private String bootstrapServers;

    @Bean
    public ConsumerFactory<String, InvoiceRequestedMessage> invoiceConsumerFactory() {
        Map<String, Object> props = new HashMap<>();
        props.put(ConsumerConfig.BOOTSTRAP_SERVERS_CONFIG, bootstrapServers);
        props.put(ConsumerConfig.KEY_DESERIALIZER_CLASS_CONFIG, StringDeserializer.class);
        props.put(ConsumerConfig.GROUP_ID_CONFIG, "invoicing");
        return new DefaultKafkaConsumerFactory<>(props,
                new StringDeserializer(),
                new JsonDeserializer<>(InvoiceRequestedMessage.class));
    }

    @Bean
    public ConcurrentKafkaListenerContainerFactory<String, InvoiceRequestedMessage> kafkaListenerContainerFactory(
            ConsumerFactory<String, InvoiceRequestedMessage> consumerFactory) {
        ConcurrentKafkaListenerContainerFactory<String, InvoiceRequestedMessage> factory =
                new ConcurrentKafkaListenerContainerFactory<>();
        factory.setConsumerFactory(consumerFactory);
        return factory;
    }
}
"""

F["invoicing/src/test/java/com/meridian/invoicing/messaging/InvoiceRequestedListenerTest.java"] = """package com.meridian.invoicing.messaging;

import com.meridian.invoicing.service.InvoiceService;
import org.junit.jupiter.api.Test;

import java.time.Instant;
import java.util.UUID;

import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;

class InvoiceRequestedListenerTest {

    private final InvoiceService invoices = mock(InvoiceService.class);
    private final InvoiceRequestedListener listener = new InvoiceRequestedListener(invoices);

    @Test
    void createsInvoiceFromMessage() {
        UUID paymentId = UUID.randomUUID();
        UUID orderId = UUID.randomUUID();
        listener.onInvoiceRequested(new InvoiceRequestedMessage(
                paymentId, orderId, 4200L, "GBP", Instant.now()));

        verify(invoices).createFromPayment(paymentId, orderId, 4200L, "GBP");
    }
}
"""

for rel, content in F.items():
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")

print(f"wrote {len(F)} files under {ROOT}")
