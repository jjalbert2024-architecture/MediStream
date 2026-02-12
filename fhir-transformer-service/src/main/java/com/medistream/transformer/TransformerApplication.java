package com.medistream.transformer;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;

@SpringBootApplication
public class TransformerApplication {
    public static void main(String[] args) {
        // This starts the Spring Boot engine and the Clinical Brain routes
        SpringApplication.run(TransformerApplication.class, args);
    }
}