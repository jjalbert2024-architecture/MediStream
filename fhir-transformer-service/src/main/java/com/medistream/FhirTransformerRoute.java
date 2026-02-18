package com.medistream;

import org.apache.camel.builder.RouteBuilder;
import org.apache.camel.model.dataformat.JsonLibrary; // Add this import
import org.springframework.stereotype.Component;
import com.medistream.transformer.HapiParser;
import com.medistream.transformer.SilverWriter;

@Component
public class FhirTransformerRoute extends RouteBuilder {
    @Override
    public void configure() throws Exception {

        from("kafka:hospital-events-raw?brokers=localhost:9093"
                + "&groupId=transformer-v2" // New group ID forces a reset
                + "&autoOffsetReset=earliest") // Reads from the beginning of the topic

                // 1. Convert to FHIR JSON String
                .bean(HapiParser.class, "toFhirJson")

                // 2. Push String to Kafka
                .to("kafka:hospital-events-fhir?brokers=localhost:9093")

                // --- THE FIX START ---
                // Convert the String body into a Jackson JsonNode
                // so SilverWriter can read it as an object
                .unmarshal().json(JsonLibrary.Jackson)
                // --- THE FIX END ---

                // 3. Now SilverWriter will receive the JsonNode it expects
                .bean(SilverWriter.class, "saveSingleObservation")

                .log("✅ Successfully transformed and saved to Silver layer.");
    }
}