package com.medistream.ingest;

import org.apache.camel.builder.RouteBuilder;
import org.springframework.stereotype.Component;

@Component
public class FileToKafkaRoute extends RouteBuilder {

    /*
    @Override
    public void configure() throws Exception {
        // 1. Consumer: Watch the '../incoming_data' folder
        // 'noop=true' means "Read the file but don't delete it" (Great for testing)
        //from("file:{{ingest.input.path}}?noop=true&delay=1000")
        from("file:{{ingest.input.path}}?noop=true&delay=1000&readLock=changed")
                .routeId("HL7-Ingest-Route")
                // 2. Log that we found a file
                .log("📥 RECEIVED: ${header.CamelFileName}")
                // 3. Producer: Send to Kafka Topic 'hospital-events-raw'
                .to("kafka:hospital-events-raw?brokers=localhost:9093")
                // 4. Log success
                .log("✅ SENT TO KAFKA: ${header.CamelFileName}");
    }*/

    /*
    @Override
    public void configure() throws Exception {
        // .done is where files go after successful Kafka push
        from("file:{{ingest.input.path}}?move=.done&delay=1000&readLock=changed")
                .routeId("HL7-Ingest-Route")
                .log("📩 RECEIVED: ${header.CamelFileName}")
                .to("kafka:hospital-events-raw?brokers=localhost:9093")
                .log("✅ SENT TO KAFKA AND MOVED TO .DONE: ${header.CamelFileName}");
    */


    @Override
    public void configure() throws Exception {
        // .done is where files go after successful Kafka push
        from("file:{{ingest.input.path}}?move=.done&delay=1000&readLock=changed")
                .routeId("HL7-Ingest-Route")
                .log("📩 RECEIVED: ${header.CamelFileName}")
                .to("kafka:hospital-events-raw?brokers=localhost:9093"
                        + "&requestRequiredAcks=all"   // Wait for Kafka to confirm receipt
                        + "&retries=0"                 // Fail immediately if network is down (don't buffer endlessly)
                        + "&producerBatchSize=0")      // Send immediately, don't batch
                .log("✅ SENT TO KAFKA AND MOVED TO .DONE: ${header.CamelFileName}");

    }
}