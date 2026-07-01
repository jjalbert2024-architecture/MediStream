package com.medistream;

import com.medistream.transformer.SilverWriter;
import org.apache.camel.builder.RouteBuilder;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;

@Component
public class FhirTransformerRoute extends RouteBuilder {

    // Link the SilverWriter so we can call the legacy parsing method
    @Autowired
    private SilverWriter silverWriter;

    @Override
    public void configure() throws Exception {

        // 1. CONSUME FROM BRONZE (RAW HL7 PIPES)
        from("kafka:hospital-events-raw?brokers={{camel.component.kafka.brokers}}" +
                "&groupId=transformer-v2" +
                "&autoOffsetReset=latest")
                .routeId("MediStream-Legacy-Transformer")

                // 2. LOG THE INCOMING PIPE MESSAGE
                .log("📥 Received Legacy HL7: ${body}")

                // 3. THE BRAIN: Send raw string directly to SilverWriter for parsing
                // This clears the 'method never used' warning in SilverWriter.java
                .bean(silverWriter, "processLegacyHL7")

                // 4. FINAL SUCCESS LOG
                .log("✅ Successfully transformed HL7 and saved to Silver layer.");
    }
}