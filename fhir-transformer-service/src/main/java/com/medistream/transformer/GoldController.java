package com.medistream.transformer;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.jdbc.core.BeanPropertyRowMapper;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/gold")
public class GoldController {

    @Autowired
    private JdbcTemplate jdbcTemplate;

    /**
     * Fetches the real-time clinical command center data for the dashboard.
     */
    @GetMapping("/command-center")
    public List<DashboardDTO> getCommandCenterData() {
        String sql = "SELECT * FROM gold.clinical_command_center";

        return jdbcTemplate.query(sql,
                new BeanPropertyRowMapper<>(DashboardDTO.class));
    }
}