package com.medistream.transformer;

import com.medistream.service.QualityGuardrails;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;

@Component
public class SilverWriter {

    private final JdbcTemplate jdbcTemplate;
    private final QualityGuardrails qualityGuardrails;

    @Autowired
    public SilverWriter(JdbcTemplate jdbcTemplate, QualityGuardrails qualityGuardrails) {
        this.jdbcTemplate = jdbcTemplate;
        this.qualityGuardrails = qualityGuardrails;
    }

    public void processLegacyHL7(String hl7Raw) {
        try {
            // --- STEP 1: PARSE ALL SEGMENTS ---
            String encounterId = "";
            String admitRaw    = "";
            String patientId   = "";
            String patientName = "";
            String gender      = "";
            String department  = "";
            String doctor      = "";
            String diagCode    = "";
            String diagName    = "";
            double heartRate   = 0;
            double systolicBp  = 0;

            for (String segment : hl7Raw.split("\n")) {
                String[] f = segment.split("\\|");

                if (segment.startsWith("MSH") && f.length > 9) {
                    admitRaw    = f[6];   // YYYYMMDDHHmm
                    encounterId = f[9];   // MSH-10 control ID = our encounter ID
                }
                else if (segment.startsWith("PID") && f.length > 3) {
                    patientId   = f[3];                        // PID-3: always required
                    if (f.length > 5) {
                        String[] nm = f[5].split("\\^");
                        patientName = (nm.length > 1 ? nm[1] + " " + nm[0] : f[5]).trim();
                    }
                    gender = f.length > 8 ? f[8] : "";        // PID-8: blank if trailing field was dropped by Java split
                }
                else if (segment.startsWith("PV1") && f.length > 3) {
                    String[] loc = f[3].split("\\^");
                    department  = loc[0];                      // PV1-3.1: dept name
                    doctor      = f.length > 7 ? f[7] : "";   // PV1-7: blank if trailing field was dropped by Java split
                }
                else if (segment.startsWith("DG1") && f.length > 3) {
                    String[] dg = f[3].split("\\^");
                    diagCode    = dg.length > 0 ? dg[0] : "";  // DG1-3.1: ICD-10 code
                    diagName    = dg.length > 1 ? dg[1] : "";  // DG1-3.2: display name
                }
                else if (segment.startsWith("OBX") && f.length > 5) {
                    String[] obs = f[3].split("\\^");
                    String   obsName = obs.length > 1 ? obs[1] : "";
                    double   val     = Double.parseDouble(f[5]);
                    if (obsName.equalsIgnoreCase("Heart Rate"))  heartRate  = val;
                    if (obsName.equalsIgnoreCase("Systolic BP")) systolicBp = val;
                }
            }

            // --- STEP 2: VALIDATE REQUIRED FIELDS ---
            String provenance = "{\"source\": \"HL7_v2_Simulator\", \"encounter_id\": \"" + encounterId + "\"}";

            if (patientId.isEmpty()) {
                qualityGuardrails.validateAndLog("patients", encounterId,
                        "Missing patient_id in PID-3", false, provenance);
                return;
            }
            if (encounterId.isEmpty()) {
                qualityGuardrails.validateAndLog("encounters", patientId,
                        "Missing encounter_id in MSH-10", false, provenance);
                return;
            }

            // --- STEP 3: VALIDATE CLINICAL RANGES ---
            boolean hrOk  = qualityGuardrails.validateAndLog("observations", encounterId,
                    "Heart Rate out of clinical range: " + heartRate,
                    qualityGuardrails.checkClinicalRange("Heart Rate", heartRate), provenance);

            boolean sbpOk = qualityGuardrails.validateAndLog("observations", encounterId,
                    "Systolic BP out of clinical range: " + systolicBp,
                    qualityGuardrails.checkClinicalRange("Systolic BP", systolicBp), provenance);

            if (!hrOk || !sbpOk) return;

            // --- STEP 4: PARSE ADMIT TIMESTAMP ---
            // Format from simulator: YYYYMMDDHHmm (12 chars)
            LocalDateTime admitTs;
            try {
                admitTs = LocalDateTime.parse(admitRaw.substring(0, 12),
                        DateTimeFormatter.ofPattern("yyyyMMddHHmm"));
            } catch (Exception e) {
                admitTs = LocalDateTime.now();
            }

            // --- STEP 5: WRITE TO SILVER (in FK dependency order) ---

            // 1. silver.patients
            jdbcTemplate.update(
                "INSERT INTO silver.patients (patient_id, patient_name, gender, updated_at, data_provenance) " +
                "VALUES (?, ?, ?, NOW(), ?::jsonb) " +
                "ON CONFLICT (patient_id) DO UPDATE SET " +
                "  patient_name = EXCLUDED.patient_name, " +
                "  gender = EXCLUDED.gender, " +
                "  updated_at = NOW()",
                patientId, patientName, gender, provenance
            );

            // 2. silver.encounters
            jdbcTemplate.update(
                "INSERT INTO silver.encounters " +
                "(encounter_id, patient_id, admit_ts, department, attending_physician, status, data_provenance) " +
                "VALUES (?, ?, ?, ?, ?, 'active', ?::jsonb) " +
                "ON CONFLICT (encounter_id) DO NOTHING",
                encounterId, patientId, admitTs, department, doctor, provenance
            );

            // 3. silver.diagnoses
            if (!diagCode.isEmpty()) {
                jdbcTemplate.update(
                    "INSERT INTO silver.diagnoses " +
                    "(encounter_id, patient_id, diagnosis_code, diagnosis_description, data_provenance) " +
                    "VALUES (?, ?, ?, ?, ?::jsonb)",
                    encounterId, patientId, diagCode, diagName, provenance
                );
            }

            // 4. silver.observations — Heart Rate
            jdbcTemplate.update(
                "INSERT INTO silver.observations " +
                "(encounter_id, patient_id, observation_type, observation_value, observation_unit, status, recorded_at, data_provenance) " +
                "VALUES (?, ?, 'Heart Rate', ?, 'bpm', 'final', ?, ?::jsonb)",
                encounterId, patientId, heartRate, admitTs, provenance
            );

            // 5. silver.observations — Systolic BP
            jdbcTemplate.update(
                "INSERT INTO silver.observations " +
                "(encounter_id, patient_id, observation_type, observation_value, observation_unit, status, recorded_at, data_provenance) " +
                "VALUES (?, ?, 'Systolic BP', ?, 'mmHg', 'final', ?, ?::jsonb)",
                encounterId, patientId, systolicBp, admitTs, provenance
            );

            System.out.println("✅ SILVER: Patient " + patientId + " | " + patientName +
                    " | " + department + " | " + diagName +
                    " | HR=" + (int)heartRate + " SBP=" + (int)systolicBp);

        } catch (Exception e) {
            System.err.println("❌ PARSE ERROR: " + e.getMessage() + " | Raw: " + hl7Raw.substring(0, Math.min(80, hl7Raw.length())));
        }
    }
}
