package com.medistream;

import ca.uhn.fhir.context.FhirContext;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class FhirConfig {
    @Bean
    public FhirContext fhirContext() {
        // Initiating for R4 - this is the standard for modern clinical data
        return FhirContext.forR4();
    }
}