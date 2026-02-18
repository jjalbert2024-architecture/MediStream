package com.medistream.transformer;

import com.fasterxml.jackson.databind.JsonNode;
import com.medistream.service.QualityGuardrails;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

@Component
public class SilverWriter {

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Autowired
    private QualityGuardrails qualityGuardrails;

    public void saveSingleObservation(JsonNode res) {
        // 1. EXTRACT IDs (Successfully working based on your logs)
        String patId = res.path("subject").path("reference").asText("").replace("Patient/", "");
        if (patId.isEmpty()) patId = res.path("patientId").asText(""); // Fallback for flat JSON

        String encId = res.path("encounter").path("reference").asText("").replace("Encounter/", "");
        if (encId.isEmpty()) encId = res.path("encounterId").asText(""); // Fallback for flat JSON

        // 2. THE VALUE FIX: Try FHIR path, then fall back to Flat path
        double value = res.path("valueQuantity").path("value").asDouble(0.0);
        if (value == 0.0) {
            value = res.path("heartRate").asDouble(0.0); // Try flat simulator field
        }

        String obsType = res.path("code").path("text").asText("Heart Rate");
        String patName = res.path("patientName").asText("Unknown Patient");
        String prov = "{\"source\": \"Python_Simulator_v2\"}";

        // 3. QUALITY CHECK
        boolean isSafe = qualityGuardrails.validateAndLog(
                "observations", encId, "Range Violation: " + obsType,
                qualityGuardrails.checkClinicalRange(obsType, value), prov
        );

        // 4. FINAL LOGIC GATE
        if (isSafe && value > 0) { // Ensure we actually have a real number
            jdbcTemplate.update("INSERT INTO silver.patients (patient_id, patient_name, updated_at) VALUES (?, ?, NOW()) ON CONFLICT (patient_id) DO UPDATE SET patient_name = EXCLUDED.patient_name, updated_at = NOW()", patId, patName);
            jdbcTemplate.update("INSERT INTO silver.encounters (encounter_id, patient_id, admit_ts, status) VALUES (?, ?, NOW(), 'Active') ON CONFLICT (encounter_id) DO NOTHING", encId, patId);

            jdbcTemplate.update(
                    "INSERT INTO silver.observations (encounter_id, patient_id, observation_type, observation_value, observation_unit, status, recorded_at, data_provenance) VALUES (?, ?, ?, ?, ?, 'final', NOW(), ?::jsonb)",
                    encId, patId, obsType, value, "bpm", prov
            );
            System.out.println("✅ SAVED TO SILVER: " + patName + " | Value: " + value);
        } else {
            // This log will now tell us EXACTLY what the code 'sees'
            System.err.println("❌ REJECTED: Code sees Value=" + value + " for Patient=" + patId);
            System.err.println("   DEBUG - Raw JSON was: " + res.toString());
        }
    }

    public void saveCondition(JsonNode conditionNode) {
        String patId = conditionNode.path("patientId").asText();
        String encId = conditionNode.path("encounterId").asText();
        String name = conditionNode.path("name").asText();
        String status = conditionNode.path("clinicalStatus").asText("active");

        jdbcTemplate.update(
                "INSERT INTO silver.conditions (encounter_id, patient_id, condition_name, clinical_status, data_provenance) " +
                        "VALUES (?, ?, ?, ?, ?::jsonb)",
                encId, patId, name, status,
                "{\"source\": \"Python_Simulator\", \"type\": \"Condition\"}"
        );

        System.out.println("✅ Condition Saved: " + name);
    }
}