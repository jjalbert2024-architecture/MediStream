package com.medistream.transformer;

import ca.uhn.fhir.context.FhirContext;
import ca.uhn.hl7v2.DefaultHapiContext;
import ca.uhn.hl7v2.HapiContext;
import ca.uhn.hl7v2.model.Message;
import ca.uhn.hl7v2.model.v25.message.ORU_R01;
import ca.uhn.hl7v2.model.v25.segment.OBX;
import ca.uhn.hl7v2.model.v25.segment.PID;
import ca.uhn.hl7v2.parser.Parser;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.hl7.fhir.r4.model.Observation;
import org.hl7.fhir.r4.model.Reference;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Component;
import org.hl7.fhir.r4.model.Narrative;

@Component
public class HapiParser {
    @Autowired
    private FhirContext fhirContext; // Injected from our Config
    private final HapiContext context = new DefaultHapiContext();
    private final ObjectMapper mapper = new ObjectMapper();

    public String toFhirJson(String rawJson) {
        try {
            JsonNode root = mapper.readTree(rawJson);
            Observation obs = new Observation();

            // Standard FHIR Mapping
            obs.setSubject(new Reference("Patient/" + root.path("patientId").asText()));
            obs.setEncounter(new Reference("Encounter/" + root.path("encounterId").asText()));

            // Metadata Enrichment (The 'Intelligence' Part)
            ObjectNode provenance = mapper.createObjectNode();
            provenance.put("source", "Python_Simulator_v2");
            provenance.put("ingestion_ts", System.currentTimeMillis());

            // We attach the provenance as a custom extension or a comment for the SilverWriter to find
            // 1. Create the Narrative object
            Narrative text = new Narrative();

            // 2. Set the status (Required in FHIR)
            text.setStatus(Narrative.NarrativeStatus.GENERATED);

            // 3. Set the content (The div must be wrapped in <div> tags)
            text.setDivAsString("<div xmlns=\"http://www.w3.org/1999/xhtml\">" + provenance.toString() + "</div>");

            // 4. Now pass the finished object to the Observation
            obs.setText(text);
            

            return fhirContext.newJsonParser().encodeResourceToString(obs);
        } catch (Exception e) {
            return rawJson;
        }
    }

    // =================================================================================
    // STRATEGY 1: MODERN JSON PARSER
    // =================================================================================
    private String convertSimulatorJsonToInternalFormat(String jsonStr) {
        // LOG: Let the developer know we hit the JSON path
        System.out.println("⚡️ HapiParser: Detected JSON format. Converting Clinical Story...");

        try {
            JsonNode raw = mapper.readTree(jsonStr);
            ObjectNode fhirLike = mapper.createObjectNode();

            // 1. Map Core Identifiers
            fhirLike.put("resourceType", "Observation");
            fhirLike.putObject("subject").put("reference", "Patient/" + raw.path("patientId").asText());

            // 2. Map Vital Sign (Primary: Heart Rate)
            fhirLike.putObject("code").put("text", "Heart Rate");
            fhirLike.putObject("valueQuantity")
                    .put("value", raw.path("heartRate").asDouble())
                    .put("unit", "bpm");

            // 3. Map Clinical Context
            fhirLike.put("status", raw.path("status").asText("Unknown"));
            fhirLike.put("doctorNote", raw.path("doctorNote").asText("Routine Vitals"));

            // 4. Preserve Timestamp
            fhirLike.put("effectiveDateTime", raw.path("timestamp").asText());

            return fhirLike.toString();

        } catch (Exception e) {
            System.err.println("❌ JSON Parsing Failed: " + e.getMessage());
            return "{}";
        }
    }

    // =================================================================================
    // STRATEGY 2: LEGACY HL7 v2 PARSER
    // =================================================================================
    private String parseHl7(String message) {
        // LOG: Let the developer know we hit the Legacy path
        System.out.println("🔧 HapiParser: Detected Legacy HL7v2 format. Parsing...");

        try {
            Parser p = context.getPipeParser();
            Message hapiMsg = p.parse(message);

            if (hapiMsg instanceof ORU_R01) {
                ORU_R01 oru = (ORU_R01) hapiMsg;

                OBX obx = oru.getPATIENT_RESULT().getORDER_OBSERVATION().getOBSERVATION().getOBX();
                PID pid = oru.getPATIENT_RESULT().getPATIENT().getPID();

                ObjectNode json = mapper.createObjectNode();
                json.put("resourceType", "Observation");

                json.putObject("code").put("text", obx.getObservationIdentifier().getText().getValue());

                try {
                    String valStr = obx.getObservationValue(0).getData().toString();
                    json.putObject("valueQuantity")
                            .put("value", Double.parseDouble(valStr))
                            .put("unit", obx.getUnits().getIdentifier().getValue());
                } catch (Exception ex) {
                    json.putObject("valueQuantity").put("value", 0.0).put("unit", "N/A");
                }

                json.putObject("subject").put("reference", "Patient/" + pid.getPatientID().getIDNumber().getValue());

                return json.toString();
            }
        } catch (Exception e) {
            System.err.println("❌ HL7 Parsing Failed: " + e.getMessage());
        }
        return "{}";
    }
}