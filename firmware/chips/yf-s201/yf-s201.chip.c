/*
 * Wokwi custom chip: water pipe with a YF-S201 hall-effect flow sensor.
 *
 * Real sensor:  F(Hz) = 7.5 * Q(L/min)  ->  450 pulses per litre (50 % duty square wave).
 *
 * Pins
 *   VCC, GND  power (not simulated electrically)
 *   OUT       pulse output, wire it to an ESP32 interrupt pin
 *   VALVE     HIGH = shut-off valve upstream is OPEN (water can flow).
 *             Pulled down: when the valve circuit is open (valve closed) there is no flow.
 *
 * Controls (sliders in the simulator)
 *   flow   demand at the tap(s) in L/min (0 = all taps closed, small values = a leak)
 *   stuck  1 = valve is mechanically stuck open (fault injection for VALVE_FAILURE tests)
 *
 * Copyright (c) 2026 Hamza Nasser, Osaid Motawi. MIT licence.
 */
#include "wokwi-api.h"
#include <stdlib.h>

#define PULSES_PER_LPM_HZ 7.5f    /* YF-S201 K-factor */
#define IDLE_POLL_US      20000   /* re-check the sliders every 20 ms while no water flows */

typedef struct {
  pin_t out;
  pin_t valve;
  uint32_t flow_attr;
  uint32_t stuck_attr;
  timer_t timer;
  uint32_t level;
} chip_state_t;

static void on_timer(void *user_data) {
  chip_state_t *chip = (chip_state_t *)user_data;

  float flow = attr_read_float(chip->flow_attr);
  bool valve_open = pin_read(chip->valve) == HIGH;
  bool stuck = attr_read_float(chip->stuck_attr) >= 0.5f;
  bool water_moving = flow > 0.0f && (valve_open || stuck);

  if (!water_moving) {
    chip->level = LOW;
    pin_write(chip->out, LOW);
    timer_start(chip->timer, IDLE_POLL_US, false);
    return;
  }

  /* Toggle the output; next edge after half a period of the current frequency */
  chip->level = !chip->level;
  pin_write(chip->out, chip->level);

  float freq_hz = PULSES_PER_LPM_HZ * flow;
  uint32_t half_period_us = (uint32_t)(500000.0f / freq_hz);
  if (half_period_us < 50) half_period_us = 50;
  timer_start(chip->timer, half_period_us, false);
}

void chip_init(void) {
  chip_state_t *chip = malloc(sizeof(chip_state_t));
  chip->out = pin_init("OUT", OUTPUT_LOW);
  chip->valve = pin_init("VALVE", INPUT_PULLDOWN);
  chip->flow_attr = attr_init_float("flow", 0.0f);
  chip->stuck_attr = attr_init_float("stuck", 0.0f);
  chip->level = LOW;

  const timer_config_t timer_config = {
    .user_data = chip,
    .callback = on_timer,
  };
  chip->timer = timer_init(&timer_config);
  timer_start(chip->timer, IDLE_POLL_US, false);
}
