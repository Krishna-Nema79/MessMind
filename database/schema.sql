-- ============================================================
-- MessMind: Daily Mess Meal Logging & Food Waste Tracking System
-- MySQL Database Schema (Weight-Based kg Measurement)
-- Scope: 35-Student Hostel Mess Operations
-- ============================================================

CREATE DATABASE IF NOT EXISTS food_waste_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE food_waste_db;

-- 1. Table for Daily Mess Records (Measured in Kilograms)
CREATE TABLE IF NOT EXISTS mess_records (
    id INT AUTO_INCREMENT PRIMARY KEY,
    record_date DATE NOT NULL,
    day_of_week VARCHAR(20) NOT NULL,
    meal_type VARCHAR(20) NOT NULL, -- Breakfast, Lunch, Snacks, Dinner
    menu_name VARCHAR(100) NOT NULL,
    resident_students INT NOT NULL DEFAULT 35,
    food_prepared_kg DECIMAL(8,2) NOT NULL,
    food_served_kg DECIMAL(8,2) NULL, -- Optional: food served in kg (if applicable)
    food_waste_kg DECIMAL(8,2) NULL,  -- Primary metric: actual measured leftover food weight (kg), NULL if ongoing
    waste_percentage DECIMAL(5,2) NULL, -- (food_waste_kg / food_prepared_kg) * 100
    notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_record_date (record_date),
    INDEX idx_meal_type (meal_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 2. Table for Surplus Food Verification & Advisory
CREATE TABLE IF NOT EXISTS surplus_advisories (
    id INT AUTO_INCREMENT PRIMARY KEY,
    record_id INT,
    date DATE NOT NULL,
    meal_type VARCHAR(20) NOT NULL,
    surplus_kg DECIMAL(8,2) NOT NULL,
    status ENUM('Pending Review', 'Safe for Donation', 'Self-Consumed/Composted', 'Discarded') DEFAULT 'Pending Review',
    food_safety_verified BOOLEAN DEFAULT FALSE,
    verified_by VARCHAR(100),
    recipient_organization VARCHAR(150),
    advisory_notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (record_id) REFERENCES mess_records(id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 3. Table for Application & Impact Settings
CREATE TABLE IF NOT EXISTS system_settings (
    `key` VARCHAR(50) PRIMARY KEY,
    value VARCHAR(255) NOT NULL,
    description VARCHAR(255) NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
