package com.medistream.transformer;

import ca.uhn.hl7v2.DefaultHapiContext;
import ca.uhn.hl7v2.HapiContext;
import ca.uhn.hl7v2.model.Message;
import ca.uhn.hl7v2.parser.Parser;
import ca.uhn.hl7v2.util.Terser;
import ca.uhn.fhir.context.FhirContext;
import org.hl7.fhir.r4.model.*;
import org.springframework.stereotype.Component;

@Component
public class HapiParser {

    private final FhirContext fhirCtx = FhirContext.forR4();
    private final HapiContext hl7Ctx = new DefaultHapiContext(); // Keep context as a field for performance

    public String toFhirJson(String hl7Message) throws Exception {
        // FIX: Define parsedMessage using the HAPI parser
        Parser hl7Parser = hl7Ctx.getGenericParser();
        Message parsedMessage = hl7Parser.parse(hl7Message);
        Terser terser = new Terser(parsedMessage);

        Bundle bundle = new Bundle();
        bundle.setType(Bundle.BundleType.TRANSACTION);

        // 1. Process MSH
        bundle.addEntry().setResource(mapMSHToMessageHeader(terser));

        // 2. Process PID (Returns a Patient object)
        Patient patient = mapPIDToPatient(terser);
        bundle.addEntry().setResource(patient);

        // 3. Process PV1 (Returns an Encounter object linked to the Patient)
        bundle.addEntry().setResource(mapPV1ToEncounter(terser, patient.getId()));

        return fhirCtx.newJsonParser().setPrettyPrint(true).encodeResourceToString(bundle);
    }

    /**
     * Maps MSH Segment: Identifies systems and message timing.
     */
    private MessageHeader mapMSHToMessageHeader(Terser t) throws Exception {
        MessageHeader header = new MessageHeader();
        header.setSource(new MessageHeader.MessageSourceComponent()
                .setName(t.get("/.MSH-3"))); // Sending App: HOSP_SIM
        return header;
    }

    /**
     * Maps PID Segment: Captures the 'Who' (Name, MRN, Gender).
     */
    private Patient mapPIDToPatient(Terser t) throws Exception {
        Patient p = new Patient();
        p.setId(t.get("/.PID-3-1")); // MRN
        p.addName().setFamily(t.get("/.PID-5-1")).addGiven(t.get("/.PID-5-2"));
        return p;
    }

    /**
     * Maps PV1 Segment: Captures the 'What' (Department, Room, and Doctor).
     * Uses HL7 v2.3 paths: PV1-3 for Location and PV1-7 for Attending Physician.
     */
    private Encounter mapPV1ToEncounter(Terser t, String patientRef) throws Exception {
        Encounter e = new Encounter();

        // 1. Link to the Patient we just created
        e.setSubject(new Reference("Patient/" + patientRef));

        // 2. Map Department & Room (PV1-3)
        // PV1-3.1 = Department (e.g., SURGERY), PV1-3.2 = Room (e.g., 436)
        String department = t.get("/.PV1-3-1");
        String room = t.get("/.PV1-3-2");

        e.addLocation().setLocation(new Reference()
                .setDisplay(department + (room != null ? " Room: " + room : "")));

        // 3. Map Attending Physician (PV1-7)
        // PV1-7.1 = Doctor ID (e.g., 475), PV1-7.2 = Doctor Name (e.g., MARTIN)
        String docId = t.get("/.PV1-7-1");
        String docName = t.get("/.PV1-7-2");

        if (docId != null || docName != null) {
            Encounter.EncounterParticipantComponent participant = e.addParticipant();

            // Use 'ATND' (attender) as the standard type for attending physician
            participant.addType(new CodeableConcept().addCoding(new Coding()
                    .setSystem("http://terminology.hl7.org/CodeSystem/v3-ParticipationType")
                    .setCode("ATND")
                    .setDisplay("attender")));

            participant.setIndividual(new Reference()
                    .setReference("Practitioner/" + docId)
                    .setDisplay("Dr. " + docName));
        }

        // 4. Set Status (Hardcoded as 'in-progress' for an A01 Admit message)
        e.setStatus(Encounter.EncounterStatus.INPROGRESS);

        return e;
    }
}