package com.medistream.transformer;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import java.time.LocalDateTime;

@Component
public class SilverWriter {

    private static final Logger log = LoggerFactory.getLogger(SilverWriter.class);

    @Autowired
    private JdbcTemplate jdbcTemplate; // Spring handles this assignment

    private final ObjectMapper mapper = new ObjectMapper();

    public void saveToSilver(String fhirJson) {
        try {
            JsonNode root = mapper.readTree(fhirJson);

            // 1. Resource Extraction
            JsonNode entry = root.path("entry");
            JsonNode patientNode = findResource(entry, "Patient");
            JsonNode encounterNode = findResource(entry, "Encounter");

            if (patientNode == null || encounterNode == null) {
                log.error("❌ Silver Writer: Received an incomplete FHIR Bundle.");
                return;
            }

            // 2. Data Mapping
            String patientId = patientNode.path("id").asText();
            String family = patientNode.path("name").get(0).path("family").asText();
            String given = patientNode.path("name").get(0).path("given").get(0).asText();
            String fullName = given + " " + family;
            String gender = patientNode.path("gender").asText();

            String encounterId = "ENC-" + System.currentTimeMillis();
            String department = encounterNode.path("location").get(0).path("location").path("display").asText();
            String doctor = encounterNode.path("participant").get(0).path("individual").path("display").asText();

            // 3. STEP ONE: QUALITY GATE
            boolean isValid = patientId != null && !patientId.trim().isEmpty();
            jdbcTemplate.update("INSERT INTO silver.quality_logs (encounter_id, rule_name, status) VALUES (?, ?, ?)",
                    encounterId, "COMPLETENESS_CHECK", isValid ? "PASSED" : "FAILED");

            if (!isValid) {
                log.warn("⚠️ Quality Gate: Record rejected for missing Patient ID.");
                return;
            }

            // 4. STEP TWO: MASTER PATIENT UPSERT
            String upsertPatientSql = """
                INSERT INTO silver.patients (patient_id, patient_name, gender, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT (patient_id) DO UPDATE SET 
                    patient_name = EXCLUDED.patient_name, 
                    gender = EXCLUDED.gender, 
                    updated_at = CURRENT_TIMESTAMP
                """;
            jdbcTemplate.update(upsertPatientSql, patientId, fullName, gender);

            // 5. STEP THREE: ENCOUNTER RECORD
            String insertEncounterSql = """
                INSERT INTO silver.encounters (encounter_id, patient_id, admit_ts, department, attending_physician, full_fhir_json)
                VALUES (?, ?, ?, ?, ?, ?::jsonb)
                """;
            jdbcTemplate.update(insertEncounterSql, encounterId, patientId, LocalDateTime.now(), department, doctor, fhirJson);

            log.info("🏥 Silver Layer: Successfully persisted admission for {} under Dr. {}", fullName, doctor);

        } catch (Exception e) {
            log.error("❌ Silver Writer Critical Error: {}", e.getMessage()); // Replaced printStackTrace
        }
    }

    private JsonNode findResource(JsonNode entry, String type) {
        for (JsonNode node : entry) {
            if (node.path("resource").path("resourceType").asText().equals(type)) {
                return node.path("resource");
            }
        }
        return null;
    }
}