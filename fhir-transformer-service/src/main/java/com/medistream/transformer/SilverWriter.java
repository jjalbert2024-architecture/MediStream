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
    private JdbcTemplate jdbcTemplate;
    private final ObjectMapper mapper = new ObjectMapper();

    public void saveToSilver(String fhirJson) {
        try {
            JsonNode root = mapper.readTree(fhirJson);
            JsonNode entries = root.path("entry");

            // 1. Extract Core Resources
            JsonNode patientNode = findResource(entries, "Patient");
            JsonNode encounterNode = findResource(entries, "Encounter");

            if (patientNode == null || encounterNode == null) return;

            String patientId = patientNode.path("id").asText();
            String encounterId = "ENC-" + System.currentTimeMillis();

            // 2. QUALITY GATE & PATIENT UPSERT
            if (patientId == null || patientId.isEmpty()) return;
            upsertPatient(patientNode, patientId);

            // 3. PERSIST ENCOUNTER
            saveEncounter(encounterNode, encounterId, patientId, fhirJson);

            // 4. NEW: PERSIST CLINICAL DATA (DIAGNOSES & VITALS)
            for (JsonNode entry : entries) {
                JsonNode res = entry.path("resource");
                String type = res.path("resourceType").asText();

                if ("Condition".equals(type)) {
                    saveDiagnosis(res, encounterId, patientId);
                } else if ("Observation".equals(type)) {
                    saveObservation(res, encounterId, patientId);
                }
            }

            log.info("🏥 Clinical Snapshot Saved: Patient {} | Encounter {}", patientId, encounterId);

        } catch (Exception e) {
            log.error("❌ Silver Writer Error: {}", e.getMessage());
        }
    }

    private void saveDiagnosis(JsonNode res, String encId, String patId) {
        String code = res.path("code").path("coding").get(0).path("code").asText();
        String desc = res.path("code").path("text").asText();

        jdbcTemplate.update(
                "INSERT INTO silver.diagnoses (encounter_id, patient_id, diagnosis_code, diagnosis_description) VALUES (?, ?, ?, ?)",
                encId, patId, code, desc);
    }

    private void saveObservation(JsonNode res, String encId, String patId) {
        String type = res.path("code").path("text").asText();
        double value = res.path("valueQuantity").path("value").asDouble();
        String unit = res.path("valueQuantity").path("unit").asText();

        jdbcTemplate.update(
                "INSERT INTO silver.observations (encounter_id, patient_id, observation_type, observation_value, observation_unit) VALUES (?, ?, ?, ?, ?)",
                encId, patId, type, value, unit);
    }

    private void upsertPatient(JsonNode p, String id) {
        String fullName = p.path("name").get(0).path("given").get(0).asText() + " " + p.path("name").get(0).path("family").asText();
        jdbcTemplate.update("""
            INSERT INTO silver.patients (patient_id, patient_name, gender, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP) ON CONFLICT (patient_id) DO UPDATE SET 
            patient_name = EXCLUDED.patient_name, updated_at = CURRENT_TIMESTAMP
            """, id, fullName, p.path("gender").asText());
    }

    private void saveEncounter(JsonNode e, String id, String pId, String json) {
        String dept = e.path("location").get(0).path("location").path("display").asText();
        String doc = e.path("participant").get(0).path("individual").path("display").asText();
        jdbcTemplate.update(
                "INSERT INTO silver.encounters (encounter_id, patient_id, admit_ts, department, attending_physician, full_fhir_json) VALUES (?, ?, ?, ?, ?, ?::jsonb)",
                id, pId, LocalDateTime.now(), dept, doc, json);
    }

    private JsonNode findResource(JsonNode entries, String type) {
        for (JsonNode n : entries) {
            if (n.path("resource").path("resourceType").asText().equals(type)) return n.path("resource");
        }
        return null;
    }
}