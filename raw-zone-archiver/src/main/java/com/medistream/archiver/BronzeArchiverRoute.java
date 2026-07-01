package com.medistream.archiver;

import org.apache.camel.builder.RouteBuilder;
import org.springframework.stereotype.Component;

@Component
public class BronzeArchiverRoute extends RouteBuilder {

    @Override
    public void configure() throws Exception {
        // 1. Consume from the raw Kafka topic
        from("kafka:hospital-events-raw?brokers={{camel.component.kafka.brokers}}" +
                "&groupId=archiver-v1" +
                "&autoOffsetReset=latest")
                .routeId("Bronze-Archiver-Route")
                .log("📥 Archiving Record: ${header.CamelFileName}")

                // 2. Prepare the modern SQL statement matching your DBeaver structure
                .setBody(simple("INSERT INTO bronze.hl7_raw " +
                        "(message_type, raw_message_content, data_provenance, ingested_at) " +
                        "VALUES ('JSON', '${body}', '{\"source\": \"Python_Simulator_v2\"}'::jsonb, NOW())"))

                // 3. Execute the insert
                .to("jdbc:dataSource")

                .log("✅ Landed in medistream_poc.bronze.hl7_raw");
    }
}