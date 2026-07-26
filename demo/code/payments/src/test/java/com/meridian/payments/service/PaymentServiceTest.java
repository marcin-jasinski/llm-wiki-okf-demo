package com.meridian.payments.service;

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
