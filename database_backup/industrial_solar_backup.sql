-- ============================================================================
-- Industrial Solar System - Clean MySQL / TiDB Cloud Schema & Reference Seed
-- Log tables start empty (0 rows) and record only user area search & Predict Power.
-- ============================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

CREATE DATABASE IF NOT EXISTS `industrial_solar`
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `industrial_solar`;

-- Table structure for `state_tariffs`
DROP TABLE IF EXISTS `state_tariffs`;
CREATE TABLE `state_tariffs` (
  `id` int NOT NULL AUTO_INCREMENT,
  `state` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `discom` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `category` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `energy_charge_per_kwh` double DEFAULT NULL,
  `fixed_charge_note` text COLLATE utf8mb4_unicode_ci,
  `export_credit_per_kwh` double DEFAULT NULL,
  `source_name` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `source_url` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `effective_date` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `verified` tinyint(1) DEFAULT '0',
  `notes` text COLLATE utf8mb4_unicode_ci,
  `last_checked` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `state` (`state`)
) ENGINE=InnoDB AUTO_INCREMENT=16 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
INSERT INTO `state_tariffs` (`id`, `state`, `discom`, `category`, `energy_charge_per_kwh`, `fixed_charge_note`, `export_credit_per_kwh`, `source_name`, `source_url`, `effective_date`, `verified`, `notes`, `last_checked`) VALUES
  (1, 'Telangana', 'TSSPDCL / TSNPDCL', 'HT-1 Industrial (11 kV)', 7.65, 'Demand charge Rs 475/kVA/month', 3.5, 'TSERC Retail Supply Tariff Order', 'https://tserc.gov.in', '2023-04-01', 0, 'Time of day (ToD) peak surcharge Rs 1.00/kWh between 06:00-10:00 and 18:00-22:00. Net metering allowed up to 1 MW.', '2024-10'),
  (2, 'Andhra Pradesh', 'APEPDCL / APSPDCL', 'HT-1 Industrial (11 kV)', 7.3, 'Demand charge Rs 475/kVA/month', 3.25, 'APERC Retail Tariff Schedule', 'https://aperc.gov.in', '2023-04-01', 0, 'APERC solar gross/net metering regulations apply. ToD charges applicable during morning and evening peak hours.', '2024-10'),
  (3, 'Karnataka', 'BESCOM', 'HT-2a Industrial', 7.1, 'Demand charge Rs 350-410/kVA/month', 3.1, 'KERC Tariff Order', 'https://kerc.karnataka.gov.in', '2023-07-01', 0, 'ToD rebate during night off-peak hours and surcharge of Rs 1.00/kWh during evening peak.', '2024-10'),
  (4, 'Tamil Nadu', 'TANGEDCO', 'HT Tariff 1A (Industrial)', 6.75, 'Demand charge Rs 550/kVA/month', 2.8, 'TNERC Comprehensive Tariff Order', 'https://www.tnerc.gov.in', '2023-07-01', 0, 'Network and wheeling charges applicable for open access. Banking of energy permitted per TNERC guidelines.', '2024-10'),
  (5, 'Maharashtra', 'MSEDCL', 'HT-1 Continuous Industrial', 8.2, 'Demand charge Rs 471/kVA/month', 3.8, 'MERC Multi-Year Tariff Order', 'https://www.merc.gov.in', '2023-04-01', 0, 'Fuel adjustment charges (FAC) extra as applicable. Surcharge during peak hours 18:00 to 22:00.', '2024-10'),
  (6, 'Gujarat', 'UGVCL / DGVCL', 'HTP-I Industrial', 6.95, 'Demand charge Rs 150-375/kVA/month', 2.25, 'GERC Tariff Schedule', 'https://gerc.org', '2023-04-01', 0, 'Base rate Rs 4.45/kWh plus average FPPPA of Rs 2.50/kWh. Solar policy allows wheeling with transmission charges.', '2024-10'),
  (7, 'Rajasthan', 'JVVNL / AVVNL', 'HT Industrial Supply', 7.55, 'Demand charge Rs 270-385/kVA/month', 3.14, 'RERC Tariff Order', 'https://rerc.rajasthan.gov.in', '2023-03-01', 0, 'ToD incentive for night consumption (15% rebate) and 15% surcharge for peak hours (06:00-09:00, 18:00-21:00).', '2024-10'),
  (8, 'Delhi', 'BSES Rajdhani / Yamuna', 'Industrial HT (11 kV)', 8.0, 'Demand charge Rs 250/kVA/month', 3.6, 'DERC Tariff Schedule', 'https://derc.gov.in', '2023-04-01', 0, 'Power purchase adjustment charge (PPAC) and pension surcharge additional. Net metering enabled up to sanctioned load.', '2024-10'),
  (9, 'Uttar Pradesh', 'UPPCL', 'HV-2 Large Industrial', 7.4, 'Demand charge Rs 400/kVA/month', 2.75, 'UPERC Retail Tariff Order', 'https://www.uperc.org', '2023-06-01', 0, 'Minimum monthly charges apply. ToD metering mandatory for connected load above 50 kW.', '2024-10'),
  (10, 'Madhya Pradesh', 'MPPKVVCL', 'HV-3 Industrial', 6.8, 'Demand charge Rs 380/kVA/month', 2.5, 'MPERC Retail Tariff Schedule', 'https://mperc.in', '2023-04-01', 0, 'Incentives for high load factor industries. Dedicated solar rooftop regulations under MPERC guidelines.', '2024-10'),
  (11, 'West Bengal', 'WBSEDCL', 'Industrial HT', 7.85, 'Demand charge Rs 380/kVA/month', 2.85, 'WBERC Tariff Order', 'https://wberc.gov.in', '2023-04-01', 0, 'Monthly variable fuel surcharge additional. Peak period surcharge applies between 17:00 and 23:00.', '2024-10'),
  (12, 'Kerala', 'KSEB', 'HT-1A Industrial', 6.6, 'Demand charge Rs 340/kVA/month', 3.2, 'KSERC Tariff Schedule', 'https://erckerala.org', '2023-07-01', 0, 'Time of day tariff with off-peak rebate of 10% between 22:00 and 06:00.', '2024-10'),
  (13, 'Punjab', 'PSPCL', 'Large Supply (Industrial)', 6.45, 'Fixed charge Rs 280-335/kVA/month', 2.7, 'PSERC Tariff Order', 'https://pserc.punjab.gov.in', '2023-04-01', 0, 'FCA applicable quarterly. Time of Day rebate applicable during winter off-peak night slots.', '2024-10'),
  (14, 'Haryana', 'DHBVN / UHBVN', 'HT Industrial (11 kV)', 6.9, 'Fixed charge Rs 290/kVA/month', 2.9, 'HERC Retail Tariff Order', 'https://herc.gov.in', '2023-04-01', 0, 'Cross subsidy surcharge and additional surcharge applicable for open access power.', '2024-10'),
  (15, 'Odisha', 'TPCODL / GRIDCO', 'Large Industry (HT)', 6.1, 'Demand charge Rs 250/kVA/month', 2.6, 'OERC Tariff Order', 'https://www.oerc.org', '2023-04-01', 0, 'ToD rebate during off-peak hours (00:00 to 06:00) of 20 paise/kWh.', '2024-10');

-- Table structure for `cost_benchmarks`
DROP TABLE IF EXISTS `cost_benchmarks`;
CREATE TABLE `cost_benchmarks` (
  `id` int NOT NULL AUTO_INCREMENT,
  `region` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `cost_per_kw` double NOT NULL,
  `source_name` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `source_url` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `as_of_date` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `notes` text COLLATE utf8mb4_unicode_ci,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=2 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
INSERT INTO `cost_benchmarks` (`id`, `region`, `cost_per_kw`, `source_name`, `source_url`, `as_of_date`, `notes`) VALUES
  (1, 'National Average (India)', 42000.0, 'MNRE Benchmark Cost', 'https://mnre.gov.in', '2024-01-01', 'Turnkey industrial rooftop solar benchmark.');

-- Table structure for `industry_benchmarks`
DROP TABLE IF EXISTS `industry_benchmarks`;
CREATE TABLE `industry_benchmarks` (
  `id` int NOT NULL AUTO_INCREMENT,
  `industry_type` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `description` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `connected_load_kw` double NOT NULL,
  `hourly_profile_json` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `source_note` text COLLATE utf8mb4_unicode_ci NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `industry_type` (`industry_type`)
) ENGINE=InnoDB AUTO_INCREMENT=7 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
INSERT INTO `industry_benchmarks` (`id`, `industry_type`, `description`, `connected_load_kw`, `hourly_profile_json`, `source_note`) VALUES
  (1, 'Light Manufacturing', 'Component assembly and packaging unit operating a daytime shift', 250.0, '[0.15, 0.15, 0.15, 0.15, 0.15, 0.18, 0.25, 0.45, 0.88, 0.92, 0.95, 0.90, 0.85, 0.90, 0.92, 0.95, 0.90, 0.85, 0.50, 0.30, 0.20, 0.18, 0.15, 0.15]', 'BENCHMARK ESTIMATE, not measured factory data (Bureau of Energy Efficiency industrial audit guidelines)'),
  (2, 'Textile Mill', 'Spinning and weaving operations running two production shifts', 500.0, '[0.35, 0.35, 0.35, 0.35, 0.35, 0.45, 0.85, 0.90, 0.92, 0.95, 0.95, 0.92, 0.90, 0.92, 0.95, 0.95, 0.92, 0.90, 0.88, 0.85, 0.80, 0.60, 0.40, 0.35]', 'BENCHMARK ESTIMATE, not measured factory data (Textile Commissionerate representative load profile)'),
  (3, 'Food Processing', 'Automated processing and packaging line with cold holding', 300.0, '[0.40, 0.40, 0.40, 0.40, 0.40, 0.45, 0.65, 0.82, 0.88, 0.92, 0.90, 0.88, 0.85, 0.88, 0.92, 0.90, 0.88, 0.82, 0.65, 0.50, 0.45, 0.42, 0.40, 0.40]', 'BENCHMARK ESTIMATE, not measured factory data (Food processing SME industrial power pattern)'),
  (4, 'Cold Storage', 'Round-the-clock perishable cold storage warehouse with thermal compressors', 180.0, '[0.65, 0.65, 0.65, 0.65, 0.65, 0.68, 0.72, 0.78, 0.85, 0.92, 0.96, 0.98, 0.98, 0.96, 0.95, 0.92, 0.88, 0.82, 0.75, 0.72, 0.70, 0.68, 0.65, 0.65]', 'BENCHMARK ESTIMATE, not measured factory data (National Centre for Cold-chain Development load guidelines)'),
  (5, 'IT & Office Park', 'Multi-tenant commercial IT campus with central HVAC and data servers', 400.0, '[0.22, 0.22, 0.22, 0.22, 0.22, 0.25, 0.35, 0.55, 0.82, 0.92, 0.95, 0.95, 0.90, 0.92, 0.95, 0.95, 0.92, 0.85, 0.60, 0.40, 0.30, 0.25, 0.22, 0.22]', 'BENCHMARK ESTIMATE, not measured factory data (Energy Conservation Building Code representative commercial profile)'),
  (6, 'Large Machining & Fabrication', 'Heavy CNC milling and fabrication shop with inductive motor loads', 750.0, '[0.12, 0.12, 0.12, 0.12, 0.12, 0.15, 0.30, 0.75, 0.88, 0.92, 0.95, 0.92, 0.85, 0.90, 0.95, 0.92, 0.88, 0.82, 0.55, 0.45, 0.30, 0.20, 0.15, 0.12]', 'BENCHMARK ESTIMATE, not measured factory data (Heavy engineering cluster empirical load data)');

-- Table structure for `weather_records`
DROP TABLE IF EXISTS `weather_records`;
CREATE TABLE `weather_records` (
  `id` int NOT NULL AUTO_INCREMENT,
  `location` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `state` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `latitude` double NOT NULL,
  `longitude` double NOT NULL,
  `temperature` double NOT NULL,
  `humidity` double NOT NULL,
  `cloud_cover` double NOT NULL,
  `wind_speed` double NOT NULL,
  `precipitation` double NOT NULL,
  `solar_radiation` double NOT NULL,
  `source` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `fetched_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_weather_fetched` (`fetched_at`,`id`),
  KEY `idx_weather_state_fetched` (`state`,`fetched_at`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Table structure for `solar_potential_records`
DROP TABLE IF EXISTS `solar_potential_records`;
CREATE TABLE `solar_potential_records` (
  `id` int NOT NULL AUTO_INCREMENT,
  `latitude` double NOT NULL,
  `longitude` double NOT NULL,
  `annual_psh` double NOT NULL,
  `monthly_json` text COLLATE utf8mb4_unicode_ci NOT NULL,
  `source` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `fetched_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_solar_potential_fetched` (`fetched_at`,`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Table structure for `prediction_logs`
DROP TABLE IF EXISTS `prediction_logs`;
CREATE TABLE `prediction_logs` (
  `id` int NOT NULL AUTO_INCREMENT,
  `endpoint` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `latitude` double DEFAULT NULL,
  `longitude` double DEFAULT NULL,
  `capacity_kw` double DEFAULT NULL,
  `predicted_value` double NOT NULL,
  `details` text COLLATE utf8mb4_unicode_ci,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_prediction_logs_created` (`created_at`,`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Table structure for `energy_analysis`
DROP TABLE IF EXISTS `energy_analysis`;
CREATE TABLE `energy_analysis` (
  `id` int NOT NULL AUTO_INCREMENT,
  `location` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `state` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `industry_type` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `estimated_daily_demand_kwh` double NOT NULL,
  `recommended_capacity_kw` double NOT NULL,
  `annual_solar_generation_kwh` double NOT NULL,
  `grid_cost` double NOT NULL,
  `hybrid_cost` double NOT NULL,
  `solar_cost` double NOT NULL,
  `annual_savings` double NOT NULL,
  `installation_cost` double NOT NULL,
  `roi_percent` double NOT NULL,
  `payback_years` double NOT NULL,
  `recommendation` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `confidence` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_energy_analysis_created` (`created_at`,`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;
