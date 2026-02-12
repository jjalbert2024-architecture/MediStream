package com.medistream.archiver;

import org.apache.camel.builder.RouteBuilder;
import org.springframework.stereotype.Component;

@Component
public class BronzeArchiverRoute extends RouteBuilder {
    @Override
    public void configure() throws Exception {
        // Consuming the raw HL7 from Kafka
        //from("kafka:hospital-events-raw?brokers=localhost:9093")
        from("kafka:hospital-events-raw?brokers=localhost:9093&autoOffsetReset=earliest")
                .routeId("Bronze-Archiver-Route")
                .log("📥 Archiving Record: ${header.CamelFileName}")
                // SQL Insert into our verified Bronze table
                .setBody(simple("INSERT INTO bronze.hl7_raw (msg_id, raw_content) VALUES ('${header.CamelFileName}', '${body}')"))
                .to("jdbc:dataSource")
                .log("✅ Landed in medistream_poc.bronze.hl7_raw");
    }
}