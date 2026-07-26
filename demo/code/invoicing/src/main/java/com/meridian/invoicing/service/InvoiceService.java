package com.meridian.invoicing.service;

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
