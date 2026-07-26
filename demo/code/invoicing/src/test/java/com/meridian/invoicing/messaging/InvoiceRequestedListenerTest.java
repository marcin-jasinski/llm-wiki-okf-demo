package com.meridian.invoicing.messaging;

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
