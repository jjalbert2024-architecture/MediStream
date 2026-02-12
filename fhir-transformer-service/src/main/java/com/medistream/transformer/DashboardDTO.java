package com.medistream.transformer;

import lombok.Data;
import java.time.LocalDateTime;

@Data // Uses Lombok to generate getters/setters
public class DashboardDTO {
    private LocalDateTime admissionTime;
    private String patientName;
    private String gender;
    private String department;
    private String doctor;
    private String primaryDiagnosis;
    private Double heartRate;
    private Double sysBp;
    private String encounterId;
}