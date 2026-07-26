package com.meridian.invoicing.domain;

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
