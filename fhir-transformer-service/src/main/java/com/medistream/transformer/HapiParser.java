package com.medistream.transformer;

import ca.uhn.hl7v2.DefaultHapiContext;
import ca.uhn.hl7v2.HapiContext;
import ca.uhn.hl7v2.model.Message;
import ca.uhn.hl7v2.util.Terser;
import ca.uhn.fhir.context.FhirContext;
import org.hl7.fhir.r4.model.*;
import org.springframework.stereotype.Component;

@Component
public class HapiParser {
    private final FhirContext fhirCtx = FhirContext.forR4();
    private final HapiContext hl7Ctx = new DefaultHapiContext();

    public String toFhirJson(String hl7Message) throws Exception {
        Message parsedMessage = hl7Ctx.getGenericParser().parse(hl7Message);
        Terser terser = new Terser(parsedMessage);

        Bundle bundle = new Bundle();
        bundle.setType(Bundle.BundleType.TRANSACTION);

        // 1. Core Segments
        bundle.addEntry().setResource(mapMSHToMessageHeader(terser));
        Patient p = mapPIDToPatient(terser);
        bundle.addEntry().setResource(p);
        bundle.addEntry().setResource(mapPV1ToEncounter(terser, p.getId()));

        // 2. Clinical Segments (DG1 & OBX)
        if (hasSegment(terser, "/.DG1-1")) {
            bundle.addEntry().setResource(mapDG1ToCondition(terser, p.getId()));
        }

        for (int i = 0; i < 2; i++) {
            if (hasSegment(terser, "/.OBX(" + i + ")-1")) {
                bundle.addEntry().setResource(mapOBXToObservation(terser, p.getId(), i));
            }
        }

        return fhirCtx.newJsonParser().setPrettyPrint(true).encodeResourceToString(bundle);
    }

    // --- CORE MAPPING METHODS (FIXES YOUR ERRORS) ---

    private MessageHeader mapMSHToMessageHeader(Terser t) throws Exception {
        MessageHeader header = new MessageHeader();
        header.setSource(new MessageHeader.MessageSourceComponent()
                .setName(t.get("/.MSH-3"))); // Sending App
        return header;
    }

    private Patient mapPIDToPatient(Terser t) throws Exception {
        Patient p = new Patient();
        p.setId(t.get("/.PID-3-1")); // MRN
        p.addName().setFamily(t.get("/.PID-5-1")).addGiven(t.get("/.PID-5-2"));

        String gender = t.get("/.PID-8");
        if ("M".equalsIgnoreCase(gender)) p.setGender(Enumerations.AdministrativeGender.MALE);
        else if ("F".equalsIgnoreCase(gender)) p.setGender(Enumerations.AdministrativeGender.FEMALE);

        return p;
    }

    private Encounter mapPV1ToEncounter(Terser t, String patientId) throws Exception {
        Encounter e = new Encounter();
        e.setStatus(Encounter.EncounterStatus.INPROGRESS);
        e.setSubject(new Reference("Patient/" + patientId));

        // Department and Room
        String dept = t.get("/.PV1-3-1");
        String room = t.get("/.PV1-3-2");
        e.addLocation().setLocation(new Reference().setDisplay(dept + " Room: " + room));

        // Attending Doctor
        String docName = t.get("/.PV1-7-2");
        if (docName != null) {
            e.addParticipant().setIndividual(new Reference().setDisplay("Dr. " + docName));
        }
        return e;
    }

    // --- CLINICAL MAPPING METHODS ---

    private Condition mapDG1ToCondition(Terser t, String patId) throws Exception {
        Condition c = new Condition();
        c.setSubject(new Reference("Patient/" + patId));
        String code = t.get("/.DG1-3-1");
        String display = t.get("/.DG1-3-2");
        c.setCode(new CodeableConcept().setText(display)
                .addCoding(new Coding().setCode(code).setDisplay(display)));
        return c;
    }

    private Observation mapOBXToObservation(Terser t, String patId, int rep) throws Exception {
        Observation obs = new Observation();
        obs.setSubject(new Reference("Patient/" + patId));
        obs.setStatus(Observation.ObservationStatus.FINAL);

        String code = t.get("/.OBX(" + rep + ")-3-1");
        String text = t.get("/.OBX(" + rep + ")-3-2");
        obs.setCode(new CodeableConcept().setText(text).addCoding(new Coding().setCode(code).setDisplay(text)));

        String val = t.get("/.OBX(" + rep + ")-5");
        String unit = t.get("/.OBX(" + rep + ")-6");
        obs.setValue(new Quantity().setValue(Double.parseDouble(val)).setUnit(unit));
        return obs;
    }

    private boolean hasSegment(Terser t, String path) {
        try { return t.get(path) != null; } catch (Exception e) { return false; }
    }
}