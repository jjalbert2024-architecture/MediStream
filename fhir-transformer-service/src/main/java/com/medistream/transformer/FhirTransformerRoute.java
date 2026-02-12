package com.medistream.transformer;

import org.apache.camel.builder.RouteBuilder;
import org.springframework.stereotype.Component;

@Component
public class FhirTransformerRoute extends RouteBuilder {
    @Override
    public void configure() throws Exception {
        // Listen to the raw HL7 topic we created in Phase 2
        from("kafka:hospital-events-raw?brokers=localhost:9093")
                .routeId("Clinical-Transformer-Route")
                .log("🧠 Processing HL7 Message: ${header.CamelFileName}")

                // Send to HapiParser for the "Brain" logic
                .bean(HapiParser.class, "toFhirJson")

                // Push the result to our new 'Clean' topic
                .to("kafka:hospital-events-fhir?brokers=localhost:9093")

                // Finally, write to the Silver database tables
                .bean(SilverWriter.class, "saveToSilver");
    }
}