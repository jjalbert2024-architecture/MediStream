package com.medistream.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import java.time.LocalDateTime;

@Service
public class QualityGuardrails {

    @Autowired
    private JdbcTemplate jdbcTemplate;

    private final ObjectMapper mapper = new ObjectMapper();

    /**
     * The "Audit Shield" logic. Logs any rejected data to silver.quality_logs.
     */
    public boolean validateAndLog(String tableName, String recordId, String ruleName, boolean isValid, String provenance) {
        if (!isValid) {
            String sql = "INSERT INTO silver.quality_logs " +
                    "(table_name, record_id, rule_violated, log_severity, data_provenance, logged_at) " +
                    "VALUES (?, ?, ?, 'ERROR', ?::jsonb, ?)";

            jdbcTemplate.update(sql, tableName, recordId, ruleName, provenance, LocalDateTime.now());
            System.err.println("❌ DATA QUALITY ERROR: " + ruleName + " for " + tableName + " ID: " + recordId);
            return false;
        }
        return true;
    }

    /**
     * Clinical Logic Gate: Ensures values make medical sense.
     */
    public boolean checkClinicalRange(String type, double value) {
        if ("Heart Rate".equalsIgnoreCase(type))  return value > 0   && value < 300;
        if ("Systolic BP".equalsIgnoreCase(type))  return value > 40  && value < 300;
        if ("Blood Glucose".equalsIgnoreCase(type)) return value > 0  && value < 1000;
        return true;
    }
}