package com.meridian.payments.legacy;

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
