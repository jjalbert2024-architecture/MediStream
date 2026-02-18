package com.medistream.ingest;

import org.apache.camel.LoggingLevel;
import org.apache.camel.builder.RouteBuilder;
import org.springframework.stereotype.Component;

@Component
public class FileToKafkaRoute extends RouteBuilder {

    @Override
    public void configure() throws Exception {

        // 🛡️ SAFETY NET: If this triggers, check the logs for "Reason: ..."
        onException(Exception.class)
                .handled(true)
                .log(LoggingLevel.ERROR, "❌ INGEST FAILED. Reason: ${exception.message}")
                .to("file:{{ingest.input.path}}/.error");

        // 🚀 THE PIPELINE
        from("file:{{ingest.input.path}}?move=.done&delay=1000&readLock=changed")
                .routeId("HL7-Ingest-Route")
                .log("📩 DETECTED: ${header.CamelFileName}")

                // 1. CRITICAL FIX: Convert File -> Text (Prevents 'length not found' error)
                .convertBodyTo(String.class)

                // 2. Filter Empty Files (Now safe to use .length())
                .filter(simple("${body} != null && ${body.length} > 0"))

                // 3. Send to Kafka on PORT 9093 (Matches your Docker Screenshot)
                .to("kafka:hospital-events-raw?brokers=localhost:9093"
                        + "&requestRequiredAcks=1"     // Wait for Leader Ack (Fast & Safe)
                        + "&retries=3"                 // Retry if network blips
                        + "&producerBatchSize=0")      // Send immediately

                .log("✅ SUCCESS: ${header.CamelFileName} sent to Kafka");
    }
}