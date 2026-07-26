package com.meridian.payments.web;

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
