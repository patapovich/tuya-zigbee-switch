#ifndef _HAL_STUB_H_
#define _HAL_STUB_H_

#include "hal/gpio.h"
#include "hal/zigbee.h"
#include <stdint.h>

// GPIO stub functions
void stub_gpio_enable_debug(int enable);
void stub_gpio_simulate_input(hal_gpio_pin_t gpio_pin, uint8_t value);
uint8_t stub_gpio_get_output(hal_gpio_pin_t gpio_pin);

// Tasks stub functions
void stub_tasks_poll(void);

// System stub functions: a power cut clears the kept byte (hal_system_kept_*)
void stub_system_power_cut(void);

// NVM stub functions
void stub_nvm_enable_debug(int enable);
void stub_nvm_set_data_dir(const char *dir);

// Zigbee stub functions
void stub_zigbee_enable_debug(int enable);
void stub_zigbee_set_network_status(hal_zigbee_network_status_t status);

/* A factory reset of a unit on no network (src/stub/hal/zigbee.c): hal_factory_reset's. */
void stub_zigbee_reset_factory_new(void);

/* The image type the config's i<n> token set (hal_zigbee_set_image_type), 0: none (the build's
 * own; src/stub/hal/ota.c). */
uint16_t stub_ota_image_type(void);

/* The stack's security record, byte 62 (zigbee/nwk_sec.h; src/stub/hal/zigbee.c): in RAM, in NV
 * (-1: none), and set in either or both, e.g. to the fault of a record taken over as it was. */
uint8_t stub_zigbee_ssib_ram(void);
int     stub_zigbee_ssib_nv(void);
void    stub_zigbee_ssib_set(uint8_t value, bool in_ram, bool in_nv);

/* The router's link status (src/stub/hal/zigbee.c): one sent as the stack's 15 s timer sends it,
 * and the count since the stub's start of all or of the unsecured ones. */
void     stub_zigbee_link_status(void);
unsigned stub_zigbee_link_statuses(bool unsecured);

/* The downlink hint's platform (zigbee/downlink_hint.h; src/stub/hal/zigbee.c): an end device
 * child added to or removed from the neighbour table (-1: the table is full), and the next
 * `count` NWK status sends without a buffer. */
int  stub_downlink_hint_child(uint16_t addr, bool is_child);
void stub_downlink_hint_no_buffer(uint32_t count);

/* A binding of the endpoint's cluster to a group (hal_zigbee_bound_group). */
void stub_zigbee_add_group_binding(uint8_t endpoint, uint16_t cluster_id, uint16_t group);
void stub_zigbee_add_binding(uint16_t short_addr, uint8_t endpoint,
                             uint16_t cluster_id);
void stub_zigbee_clear_bindings(void);
hal_zigbee_endpoint *stub_zigbee_get_endpoints(uint8_t *count);
hal_zigbee_cmd_result_t stub_zigbee_simulate_command(uint8_t endpoint,
                                                     uint16_t cluster_id,
                                                     uint8_t command_id,
                                                     void *payload,
                                                     uint16_t payload_len);
hal_zigbee_cmd_result_t
stub_zigbee_simulate_command_without_activity(uint8_t endpoint,
                                              uint16_t cluster_id,
                                              uint8_t command_id,
                                              void *payload,
                                              uint16_t payload_len);

/* Scenes support: the group table (Groups cluster commands are the stack's on Telink), a
 * command to a group (to every member endpoint, no responses) and its removal hook. */
int  stub_zigbee_group_add(uint8_t endpoint, uint16_t group_id);
void stub_zigbee_group_remove(uint8_t endpoint, uint16_t group_id, bool all);
hal_zigbee_cmd_result_t stub_zigbee_simulate_group_command(uint16_t group_id, uint16_t cluster_id,
                                                           uint8_t command_id, void *payload,
                                                           uint16_t payload_len);
void stub_simulate_zigbee_attribute_write(uint8_t endpoint, uint16_t cluster_id,
                                          uint16_t attribute_id);

// ADC stub functions
void stub_set_adc_voltage_mv(uint16_t voltage_mv);
void stub_set_battery_voltage_mv(uint16_t voltage_mv);

// Millis stub functions
void stub_millis_init();
void stub_millis_freeze();
void stub_millis_unfreeze();
void stub_millis_step(uint64_t step);
void stub_millis_skew(uint32_t reads);

/* UART test hooks, see src/stub/hal/uart.c. Chunk max 0: injected bytes are
 * a plain byte stream; N: every injection is one DMA chunk (what the MCU sent
 * back to back), dropped whole if over N bytes. fail_writes: the next `count`
 * writes fail as a wedged UART does. */
void     stub_uart_inject_rx(const uint8_t *data, uint16_t len);
uint16_t stub_uart_take_tx(uint8_t *out, uint16_t max);
void     stub_uart_set_dma_chunk_max(uint16_t max);
void     stub_uart_fail_writes(uint16_t count);
uint16_t stub_uart_init_count(void);

#endif // _HAL_STUB_H_
