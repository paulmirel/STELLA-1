# calibration page
# Copyright NASA 2026 under MIT open source license
# Author Paul Mirel

import displayio
from adafruit_display_text import label
import vectorio
import terminalio
from .classm_page import Page
from software_modules import functionm_file, devicem_neopixel
import time
import gc
import board
import busio
import rtc
import adafruit_tca9548a
import adafruit_as5600
from software_modules import spectralm_as7341
from software_modules import spectralm_as7343
from software_modules import spectralm_as7265x
from software_modules import spectralm_tcs3448
from software_modules import spectralm_null_sensor
import adafruit_ds3231
from adafruit_pca9685 import PCA9685

filter_wheel_F = 4 #2, 3, 4 ## Must set manually here, filter wheels do not autorecognize

start_at_sensor_position = 0 ## to restart a cycle in the middle after an unfortunate reboot. Change this back to 0 for any new wheel.

monochrometer_bandwidth_nm = 5
monochrometer_active_wavelength_nm = 360#360
monochrometer_wavelength_step_nm = 5

class Calibration_Page( Page ):
    def __init__( self, instrument, onboard_neopixel ):
        super().__init__()
        self.page_name = "Calibration"
        self.palette = instrument.palette
        self.onboard_neopixel = onboard_neopixel
        self.instrument = instrument
        self.selection = 0
        self.selection_count = 0
        self.last_selection = 0
        self.field_selected = False
        self.field_greyed_index = 19
        self.field_selected_color_index = 5
        self.field_not_selected_color_index = 9
        self.plot_active = False
        self.active_sensor_index = 0
        self.max_counts = 65535
        self.high_value = False
        self.exposure_quality = False
        self.exposure_target_fraction_high = 0.95
        self.exposure_target_fraction_list = [0.95, 0.6]
        self.exposure_target_fraction_low = 0.5
        self.saturated = False
        self.status_index = 0
        self.status_list = ["OK","BUSY","TBD","LOWB","NOSD","FAIL"]
        self.adc_sensor = False
        self.supply_5V = False
        self.supply_5V_on = False
        self.dac = False
        for sensor in self.instrument.sensors_present:
            if sensor.name == "supply_5V":
                self.supply_5V = sensor
            if sensor.pn == "max1704x":
                self.bat = sensor
        self.mmt_number = 0
        self.measuring = False
        self.precision_real_time_clock = adafruit_ds3231.DS3231(self.instrument.i2c_bus)
        self.sync_system_clock()
        self.filter_text = " -- "
        self.monochrometer_bandwidth_nm = monochrometer_bandwidth_nm
        self.monochrometer_wavelength_step_nm = monochrometer_wavelength_step_nm
        self.monochrometer_active_wavelength_nm = monochrometer_active_wavelength_nm
        self.monochrometer_set = False
        self.monochrometer_mode_10 = False
        self.monochrometer_mode_11 = False
        self.external_sensor_mode = False
        if self.instrument.muxes_found:
            print("muxes_found:",self.instrument.muxes_found)
            if 7 in self.instrument.muxes_found:
                print("monochrometer_mode_11 startup")
                self.monochrometer_mode_11 = True
                self.mux_8_to_1 = adafruit_tca9548a.TCA9548A(self.instrument.i2c_bus, address = 0x77)
            elif 1 in self.instrument.muxes_found:
                print("monochrometer_mode_10 startup")
                self.monochrometer_mode_10 = True
                self.mux_8_to_1 = adafruit_tca9548a.TCA9548A(self.instrument.i2c_bus, address = 0x71)
                if 2 in self.instrument.muxes_found:
                    self.mux_8_to_1_B = adafruit_tca9548a.TCA9548A(self.instrument.i2c_bus, address = 0x72)
            elif 0 in self.instrument.muxes_found:
                self.mux_8_to_1 = adafruit_tca9548a.TCA9548A(self.instrument.i2c_bus)
                print("regular mode startup")
            else:
                self.external_sensor_mode = True
        else:
            self.mux_8_to_1 = False
            self.auto_exposure = False
            self.sensor_wheel_number = "none"
            self.external_sensor_mode = True
            self.spectral_sensors = False
            print()
            print("sensor mux not found, initiate external sensor mode")
        self.spectral_sensors = []
        if self.mux_8_to_1:
            self.auto_exposure = True

            for index in range (0,8):
                active_sensor = False
                active_sensor = spectralm_as7265x.initialize_as7265x_spectrometer( self.instrument, alt_bus=self.mux_8_to_1[index] )
                if not active_sensor:
                    active_sensor = spectralm_as7343.initialize_as7343_spectrometer(self.instrument, alt_bus=self.mux_8_to_1[index])
                if not active_sensor:
                    active_sensor = spectralm_as7341.initialize_as7341_spectrometer(self.instrument, alt_bus=self.mux_8_to_1[index])
                if not active_sensor:
                    active_sensor = spectralm_tcs3448.initialize_tcs3448_spectrometer(self.instrument, alt_bus=self.mux_8_to_1[index])
                if active_sensor:
                    self.spectral_sensors.append ( active_sensor )

            if self.monochrometer_mode_10:
                for index in range (0,8):
                    active_sensor = False
                    active_sensor = spectralm_as7265x.initialize_as7265x_spectrometer( self.instrument, alt_bus=self.mux_8_to_1_B[index] )
                    if not active_sensor:
                        active_sensor = spectralm_as7343.initialize_as7343_spectrometer(self.instrument, alt_bus=self.mux_8_to_1_B[index])
                    if not active_sensor:
                        active_sensor = spectralm_as7341.initialize_as7341_spectrometer(self.instrument, alt_bus=self.mux_8_to_1_B[index])
                    if not active_sensor:
                        active_sensor = spectralm_tcs3448.initialize_tcs3448_spectrometer(self.instrument, alt_bus=self.mux_8_to_1_B[index])
                    if active_sensor:
                        self.spectral_sensors.append ( active_sensor )

            null_sensor = spectralm_null_sensor.initialize_null_spectrometer(self.instrument)
            temporary_spectral_sensors = []
            if self.monochrometer_mode_10:
                sensor_map_list = 99,4,5,6,7,3,2,1,0,8,9,10,11
            elif self.monochrometer_mode_11:
                sensor_map_list = 99,0,0,1,1,2,2,3,4,5
            else:
                sensor_map_list = 0,1,2,3,4,5,6

            for index in range (0,len(sensor_map_list)):
                if index == 0 and (self.monochrometer_mode_10 or self.monochrometer_mode_11):
                    temporary_spectral_sensors.append(null_sensor)
                else:
                    temporary_spectral_sensors.append(self.spectral_sensors[sensor_map_list[index]])

            self.spectral_sensors = temporary_spectral_sensors

            for active_sensor in self.spectral_sensors:
                if active_sensor.pn == "ASD":
                    pass
                elif active_sensor.pn == "as7265x":
                    active_sensor.lamp_on(0)
                    time.sleep(0.5)
                    active_sensor.lamp_off(0)
                    time.sleep(0.1)
                else:
                    active_sensor.lamp_on()
                    time.sleep(0.5)
                    active_sensor.lamp_off()

            self.sensor_wheel_number = False
            if self.spectral_sensors:
                if self.monochrometer_mode_10:
                    self.sensor_wheel_number = 10
                    from configuration_files import cal_lookup_wheel_10
                    self.magnetic_angle_values = getattr(cal_lookup_wheel_10, "magnetic_angle_values", False)
                    self.angle_offsets = getattr(cal_lookup_wheel_10, "magnetic_angle_offsets", False)
                    self.servo_position_values = getattr(cal_lookup_wheel_10, "servo_position_values", False)
                    self.spectral_sensor_tracking_numbers = getattr(cal_lookup_wheel_10, "tracking_numbers", False)
                elif self.spectral_sensors[1].pn == "as7341":
                    self.sensor_wheel_number = 1
                    from configuration_files import cal_lookup_wheel_1
                    self.magnetic_angle_values = getattr(cal_lookup_wheel_1, "magnetic_angle_values", False)
                    self.angle_offsets = getattr(cal_lookup_wheel_1, "magnetic_angle_offsets", False)
                    self.servo_position_values = getattr(cal_lookup_wheel_1, "servo_position_values", False)
                    self.spectral_sensor_tracking_numbers = getattr(cal_lookup_wheel_1, "tracking_numbers", False)
                elif self.spectral_sensors[1].pn == "as7343":
                    self.sensor_wheel_number = 3
                    from configuration_files import cal_lookup_wheel_3
                    self.magnetic_angle_values = getattr(cal_lookup_wheel_3, "magnetic_angle_values", False)
                    self.angle_offsets = getattr(cal_lookup_wheel_3, "magnetic_angle_offsets", False)
                    self.servo_position_values = getattr(cal_lookup_wheel_3, "servo_position_values", False)
                    self.spectral_sensor_tracking_numbers = getattr(cal_lookup_wheel_3, "tracking_numbers", False)
                elif self.spectral_sensors[1].pn == "tcs3448":
                    #self.max_counts = 61181
                    self.sensor_wheel_number = 8
                    from configuration_files import cal_lookup_wheel_8
                    self.magnetic_angle_values = getattr(cal_lookup_wheel_8, "magnetic_angle_values", False)
                    self.angle_offsets = getattr(cal_lookup_wheel_8, "magnetic_angle_offsets", False)
                    self.servo_position_values = getattr(cal_lookup_wheel_8, "servo_position_values", False)
                    self.spectral_sensor_tracking_numbers = getattr(cal_lookup_wheel_8, "tracking_numbers", False)
                elif self.spectral_sensors[1].pn == "as7265x":
                    if self.monochrometer_mode_11:
                        self.sensor_wheel_number = 11
                        from configuration_files import cal_lookup_wheel_11
                        self.magnetic_angle_values = getattr(cal_lookup_wheel_11, "magnetic_angle_values", False)
                        self.angle_offsets = getattr(cal_lookup_wheel_11, "magnetic_angle_offsets", False)
                        self.servo_position_values = getattr(cal_lookup_wheel_11, "servo_position_values", False)
                        self.spectral_sensor_tracking_numbers = getattr(cal_lookup_wheel_11, "tracking_numbers", False)
                    else:
                        self.sensor_wheel_number = 5
                        from configuration_files import cal_lookup_wheel_5
                        self.magnetic_angle_values = getattr(cal_lookup_wheel_5, "magnetic_angle_values", False)
                        self.angle_offsets = getattr(cal_lookup_wheel_5, "magnetic_angle_offsets", False)
                        self.servo_position_values = getattr(cal_lookup_wheel_5, "servo_position_values", False)
                        self.spectral_sensor_tracking_numbers = getattr(cal_lookup_wheel_5, "tracking_numbers", False)
                print()
                print( "sensor_wheel_number =", self.sensor_wheel_number )
                #print( "magnetic_angle_values =",self.magnetic_angle_values )
                #print( "servo_position_values =",self.servo_position_values )
                #print( "spectral_sensor_tracking_numbers = ", self.spectral_sensor_tracking_numbers )
                #print()
                self.sensor_wheel_waypoints = []
                for index in range (0, len(self.servo_position_values)-1):
                    self.sensor_wheel_waypoints.append(int((self.servo_position_values[index]+self.servo_position_values[index+1])/2))

                self.latest_data_list =[]
                for index in range (0, 20):
                    self.latest_data_list.append(0)


        if self.monochrometer_mode_10 or self.monochrometer_mode_11:
            pass
        else:

            if filter_wheel_F == 2:
                from configuration_files import cal_lookup_wheel_F2
                filter_config_file = cal_lookup_wheel_F2
            if filter_wheel_F == 3:
                from configuration_files import cal_lookup_wheel_F3
                filter_config_file = cal_lookup_wheel_F3
            if filter_wheel_F == 4:
                from configuration_files import cal_lookup_wheel_F4
                filter_config_file = cal_lookup_wheel_F4

            self.filter_wheel_number = "F{}".format(filter_wheel_F)
            self.filter_wheel_magnetic_angle_values = getattr(filter_config_file, "magnetic_angle_values", False)
            self.filter_wheel_angle_offsets = getattr(filter_config_file, "magnetic_angle_offsets", False)
            self.filter_wheel_servo_position_values = getattr(filter_config_file, "servo_position_values", False)
            self.filter_part_numbers = getattr(filter_config_file, "part_numbers", False)
            self.filter_manufacturer = getattr(filter_config_file, "manufacturer", False)
            self.filter_optical_values = getattr(filter_config_file, "optical_values", False)
            self.filter_optical_value_abbreviations = getattr(filter_config_file, "optical_value_abbreviations", False)
            self.filter_wheel_position_labels = getattr(filter_config_file, "filter_wheel_position_labels", False)
            print( "filter_wheel_number =", self.filter_wheel_number )
            #print( "filter_wheel_magnetic_angle_values =",self.filter_wheel_magnetic_angle_values )
            #print( "filter_wheel_servo_position_values =",self.filter_wheel_servo_position_values )
            print()

            self.filter_wheel_waypoints = []
            for index in range (0, len(self.filter_wheel_servo_position_values)-1):
                self.filter_wheel_waypoints.append(int((self.filter_wheel_servo_position_values[index]+self.filter_wheel_servo_position_values[index+1])/2))
            #print( "filter_wheel_waypoints =",self.filter_wheel_waypoints )
            self.filter_wheel_angle_sensor = adafruit_as5600.AS5600(self.instrument.i2c_bus, address = 0x46 )
        pca = PCA9685(self.instrument.i2c_bus)
        pca.frequency = 60
        self.filter_servo = pca.channels[0]
        self.sensor_servo = pca.channels[15]
        self.filter_servo.duty_cycle = 0
        self.sensor_servo.duty_cycle = 0
        if self.external_sensor_mode:
            self.sensor_wheel_angle_sensor = False
        else:
            if self.monochrometer_mode_10:
                self.sensor_wheel_angle_sensor = adafruit_as5600.AS5600(self.mux_8_to_1_B[0])
            else:
                self.sensor_wheel_angle_sensor = adafruit_as5600.AS5600(self.mux_8_to_1[7])


        self.sensor_wheel_position_known = False
        self.filter_wheel_position_known = False
        self.sensor_wheel_position = 0
        self.filter_wheel_position = 0
        self.pause = False


        precision_date_time = self.get_date_and_time()
        if self.external_sensor_mode:
            self.filename = "STELLA_cal_{}_{}.csv".format("external_sensor", precision_date_time)
            data_header_line = "mmt,date_time,filter_wheel,filter_position,filter_pn,filter_value"
        elif self.monochrometer_mode_11:
            self.filename = "STELLA_cal_MC_{}_{}.csv".format(self.spectral_sensors[0].pn, precision_date_time)
            data_header_line = "mmt,date_time,requested_bandwidth_nm,requested_peak_wavelength_nm,sensor_wheel,sensor_position,sensor_pn,gain,intg_time_ms,WL,BW,C0,C1,C2,C_avg"
        elif self.monochrometer_mode_10:
            self.filename = "STELLA_cal_MC_hybrid_{}.csv".format(precision_date_time)
            data_header_line = "mmt,date_time,requested_bandwidth_nm,requested_peak_wavelength_nm,sensor_wheel,sensor_position,sensor_pn,gain,intg_time_ms,WL,BW,C0,C1,C2,C_avg"
        else:
            self.filename = "STELLA_cal_{}_{}.csv".format(self.spectral_sensors[0].pn, precision_date_time)
            data_header_line = "mmt,date_time,filter_wheel,sensor_wheel,sensor_pn,sensor_position,filter_position,filter_pn,filter_value,gain,intg_time_ms,WL,BW,C0,C1,C2,C_avg,value_normalized_per_s,value_normalized_per_s_nm"

        print("Filename =",self.filename)

        if self.write_line( data_header_line ):
            print("successful write data header to cal file")
            print("loading interface graphics...")
        else:
            print("cannot write to cal file")
            print("re-insert SD card and restart.")
            self.stall()

        self.mmt_number = 0



    def run_monochrometer_sequence(self):
        start_sequence = time.monotonic()
        print()
        print()
        precision_date_time = self.get_date_and_time()
        self.measuring = True
        self.instrument.update_batch()
        #print("run monochrometer sequence")
        self.go_to_sensor_position(position = 0)
        self.monochrometer_set = False
        print("Set the monochrometer to {}nm, and then toggle MC SET to YES".format(self.monochrometer_active_wavelength_nm))
        self.filter_text = "MC>{}nm".format(self.monochrometer_active_wavelength_nm)
        while not self.monochrometer_set:
            time.sleep(0.1)
            self.instrument.handle_inputs()
            self.update_values()
        print()
        print("make a measurement with the ASD, then click run to continue")
        self.filter_text = "meas ASD"
        self.pause = True
        while self.pause:
            time.sleep(0.1)
            self.instrument.handle_inputs()
            self.update_values()
        self.filter_text = "running"
        self.update_values()
        for position in range (1, len(self.spectral_sensors)):
            self.go_to_sensor_position(position)
            self.update_values()
            active_sensor = self.spectral_sensors[self.sensor_wheel_position]
            if False:
                active_sensor.lamp_on()
                time.sleep(1)
                active_sensor.lamp_off()
                time.sleep(1)
            number_of_channels = len(active_sensor.wavelength_bands_nm)
            data_list = []
            if self.auto_exposure:
                gain_in_use, intg_time_ms_in_use = self.autoset_exposure()
            for cycle in range (0,3):
                self.mmt_number +=1
                print("measurement cycle", cycle)
                self.text_areas[26].text = "C{}".format(cycle)
                data_list.append( self.measure())
                self.instrument.handle_inputs()

            avg_values = []
            for index in range (0, number_of_channels ):
                avg_values.append(0)
            for handle in range (0,3):
                for index in range (0, number_of_channels):
                    avg_values[index] += data_list[handle][index]
            for index in range (0, number_of_channels):
                avg_values[index] = round(avg_values[index]/3,3)


            for index in range (0, number_of_channels):
                line = "{},".format(self.mmt_number)
                line += "{},".format(precision_date_time)
                line += "{},".format(self.monochrometer_bandwidth_nm)
                line += "{},".format(self.monochrometer_active_wavelength_nm)
                line += "{},".format(self.sensor_wheel_number)
                line += "{},".format(position)
                line += "{},".format(active_sensor.pn)
                line += "{},".format(gain_in_use)
                line += "{},".format(intg_time_ms_in_use)
                line += "{},".format(active_sensor.wavelength_bands_nm[index])
                line += "{},".format(active_sensor.bandwidths_nm[index])
                line += "{},".format(data_list[0][index]) #C0
                line += "{},".format(data_list[1][index]) #C1
                line += "{},".format(data_list[2][index]) #C2
                line += "{}".format(avg_values[index])
                print(line)
                self.write_line(line)
                self.instrument.check_inputs()
            time.sleep(1)

        self.monochrometer_active_wavelength_nm += self.monochrometer_wavelength_step_nm
        self.monochrometer_set = False
        self.measuring = False
        #self.mmt_number +=1
        self.filter_text = " -- "
        self.update_values()
        end_sequence = time.monotonic()
        cycle_time = end_sequence - start_sequence
        cycle_minutes = round(cycle_time/60,0)
        print()
        print("cycle time including operator time for MC and ASD = {}s = {}m".format(cycle_time, int(cycle_minutes)))
        print("cycle complete. click RUN to continue at next wavelength.")

    def run_measurement_sequence(self):
        sequence_start = time.monotonic()
        self.instrument.button_pressed = False
        self.cancel = False
        self.measuring = True
        self.instrument.update_batch()
        if self.external_sensor_mode:
            for filter_position in range(start_at_sensor_position, 9):
                if not self.cancel:
                    print("next filter")
                    self.text_areas[26].text = "nextF"
                    self.go_to_filter_position(position = filter_position)
                    self.mmt_number +=1
                    line = "{},".format(self.mmt_number)
                    line += "{},".format(self.get_date_and_time())
                    line += "{},".format(self.filter_wheel_number)
                    line += "{},".format(self.filter_wheel_position_labels[filter_position])
                    line += "{},".format(self.filter_part_numbers[filter_position])
                    line += "{}".format(self.filter_optical_values[filter_position])
                    print(line)
                    self.write_line(line)
                    self.pause = True
                    while self.pause:
                        self.instrument.handle_inputs()
                        self.update_values()
                        time.sleep(0.1)
        else:
            print("starting measurement sequence")
            self.text_areas[26].text = "start"
            for sensor_position in range(0, len(self.spectral_sensors)):
                if not self.cancel:
                    sensor_start = time.monotonic()
                    print("next sensor: {} (if it stalls here, check that the sensor motor is connected to the driver)".format(sensor_position))
                    self.text_areas[26].text = "nextS"
                    self.go_to_sensor_position(position = sensor_position)
                    active_sensor =  self.spectral_sensors[self.sensor_wheel_position]
                    if active_sensor.pn == "tcs3448":
                        self.exclusion_indicies = 11, 7, 6
                    else:
                        self.exclusion_indicies = False
                    number_of_channels = len(active_sensor.wavelength_bands_nm)
                    bandwidths = active_sensor.bandwidths_nm
                    self.instrument.handle_inputs()
                    filter_max = 9
                    if active_sensor.pn == "as7265x" and filter_wheel_F == 2: filter_max = 6
                    #filter_max = 1 ### TBD remove this ---- this is here to cycle sensors only, on the empty filter position
                    for filter_position in range(0, filter_max):
                        if not self.cancel:
                            filter_start = time.monotonic()
                            print("next filter: {} (if it stalls here, check that the filter motor is connected to the driver)".format(filter_position))
                            self.text_areas[26].text = "nextF"
                            self.go_to_filter_position(position = filter_position)
                            #### setup
                            once_thru = True
                            if filter_wheel_F == 2:
                                sweep = True
                                self.exposure_target_fraction_high = 0.95
                                self.auto_exposure = True
                                best_exposure_gain = 0
                                best_exposure_integration_time_ms = 0
                                integration_sweep = True
                                gain_sweep = False
                            else:
                                sweep = False
                                integration_sweep = False
                                gain_sweep = False
                                self.exposure_target_fraction_high = 0.85
                                self.auto_exposure = True

                            #### loop
                            hold = False
                            while (sweep or once_thru) and not self.cancel:
                                if sweep and not once_thru:
                                    self.auto_exposure = False
                                    if gain_sweep:
                                        gain_index = active_sensor.gain_index - 1
                                        print()
                                        print( "Gain index:", gain_index)
                                        if gain_index < 1 :
                                            gain_index = 0
                                            sweep = False
                                        gain_in_use = active_sensor.set_gain(gain_index)
                                        print( "Gain value:", gain_in_use)
                                        self.update_values()
                                    if not integration_sweep and not gain_sweep:
                                        gain_sweep = True
                                        gain_index = active_sensor.gain_list.index(best_exposure_gain)
                                        gain_in_use = active_sensor.set_gain(gain_index)
                                        time.sleep(0.1)
                                        target_intg_value_ms = best_exposure_integration_time_ms
                                        intg_value_ms = min(active_sensor.integration_time_ms_list, key=lambda value:abs(value - target_intg_value_ms))
                                        integration_time_index = active_sensor.integration_time_ms_list.index(intg_value_ms)
                                        intg_time_ms_in_use = active_sensor.set_integration_time(integration_time_index)
                                        self.measure() #make a throw away measurement, needed to clear the registers.
                                        self.update_values()
                                        #hold = True
                                    if integration_sweep:
                                        integration_time_index = active_sensor.integration_time_index - 3
                                        print()
                                        print( "Integration time index:", integration_time_index)
                                        if integration_time_index < 1 :
                                            integration_time_index = 0
                                            integration_sweep = False
                                        intg_time_ms_in_use = active_sensor.set_integration_time(integration_time_index)
                                        print( "Integration time value ms:", intg_time_ms_in_use)
                                        time.sleep(0.1)
                                        self.update_values()
                                data_list = []
                                data_list.append(active_sensor.wavelength_bands_nm)
                                data_list.append(self.get_date_and_time())
                                data_list.append(self.filter_wheel_number)
                                data_list.append(self.sensor_wheel_number)
                                data_list.append(active_sensor.pn)
                                data_list.append(sensor_position)
                                data_list.append(self.filter_wheel_position_labels[filter_position])
                                data_list.append(self.filter_part_numbers[filter_position])
                                data_list.append(self.filter_optical_values[filter_position])
                                if self.auto_exposure:
                                    gain_in_use, intg_time_ms_in_use = self.autoset_exposure()
                                    best_exposure_gain = gain_in_use
                                    best_exposure_integration_time_ms = intg_time_ms_in_use
                                data_list.append( gain_in_use )
                                data_list.append( intg_time_ms_in_use )
                                for cycle in range (0,3):
                                    self.mmt_number +=1
                                    data_list.append( self.mmt_number)
                                    print("measurement cycle", cycle)
                                    self.text_areas[26].text = "C{}".format(cycle)
                                    data_list.append( self.measure())
                                    self.instrument.handle_inputs()
                                    while self.pause:
                                        self.instrument.handle_inputs()
                                        self.update_values()
                                        time.sleep(0.1)
                                self.plot()
                                self.update_values()
                                data_handles = [12,14,16]
                                avg_values = []
                                normalized_values_per_s = []
                                normalized_values_per_s_nm = []
                                for index in range (0, number_of_channels ):
                                    avg_values.append(0)
                                for handle in data_handles:
                                    for index in range (0, number_of_channels):
                                        avg_values[index] += data_list[handle][index]
                                for index in range (0, number_of_channels):
                                    avg_values[index] = round(avg_values[index]/3,3)
                                    norm_per_s = round(1000*avg_values[index]/gain_in_use/intg_time_ms_in_use,3)
                                    normalized_values_per_s.append(norm_per_s)
                                    normalized_values_per_s_nm.append(round(norm_per_s/ bandwidths[index],5))
                                data_list.append(avg_values)
                                data_list.append(normalized_values_per_s)
                                data_list.append(normalized_values_per_s_nm)
                                #print( data_list )
                                for index in range (0, number_of_channels):
                                    line = "{},".format(data_list[11]) #mmt_number
                                    line += "{},".format(data_list[1]) #date_time
                                    line += "{},".format(data_list[2]) #filter wheel
                                    line += "{},".format(data_list[3]) #sensor wheel
                                    line += "{},".format(data_list[4]) #sensor pn
                                    line += "{},".format(data_list[5]) #sensor position
                                    line += "{},".format(data_list[6]) #filter position
                                    line += "{},".format(data_list[7]) #filter pn
                                    line += "{},".format(data_list[8]) #filter value
                                    line += "{},".format(data_list[9]) #gain
                                    line += "{},".format(data_list[10]) #intg time ms
                                    line += "{},".format(data_list[0][index]) #channel WL nm
                                    line += "{},".format(bandwidths[index]) #channel BW nm
                                    line += "{},".format(data_list[data_handles[0]][index]) #C0
                                    line += "{},".format(data_list[data_handles[1]][index]) #C1
                                    line += "{},".format(data_list[data_handles[2]][index]) #C2
                                    line += "{},".format(data_list[17][index]) #averages
                                    line += "{},".format(data_list[18][index]) # norm per s
                                    line += "{}".format(data_list[19][index]) # norm per s nm
                                    print(line)
                                    self.write_line(line)
                                    self.instrument.check_inputs()
                                once_thru = False
                                if hold:
                                    self.stall()
                                    hold = False
                        filter_stop = time.monotonic()
                        print( "filter cycle time: {}s".format( filter_stop - filter_start ))
                    sensor_stop = time.monotonic()
                    print( "Sensor cycle time: {}s".format( sensor_stop - sensor_start ))
        self.measuring = False
        sequence_end = time.monotonic()
        print()
        print()
        print("measurement sequence elapsed time in minutes =", (sequence_end - sequence_start)/60)
        print("measurement number = ", self.mmt_number)


    def make_a_single_measurement(self):
        self.measuring = True
        bypass = False
        if not self.sensor_wheel_position_known:
            self.go_to_sensor_position()
        if self.monochrometer_mode_10 or self.monochrometer_mode_11:
            if self.sensor_wheel_position == 0:
                bypass = True
        else:
            if not self.filter_wheel_position_known:
                self.go_to_filter_position()
        if bypass:
            pass
        else:
            if self.auto_exposure:
                self.autoset_exposure()
            self.latest_data_list = self.measure()
            if self.monochrometer_mode_11:
                print(self.spectral_sensors[self.sensor_wheel_position].chip_number_in_wavelength_order)
                print(self.spectral_sensors[self.sensor_wheel_position].wavelength_bands_nm)
            print(self.latest_data_list)
            #print("TBD: write single measurement to file, not currently active")#TBD
        self.measuring = False

    def autoset_exposure(self):
        include_all = True
        self.text_areas[26].text = "setexp"
        self.text_areas[9].text = "..."
        self.text_areas[10].text = "..."
        self.text_areas[11].text = " -"
        self.text_areas[12].text = "-"
        active_sensor =  self.spectral_sensors[self.sensor_wheel_position]
        maxed_out = False
        saturated = False
        gain_list = active_sensor.gain_list
        integration_time_ms_list = active_sensor.integration_time_ms_list

        starting_gain_value = 1
        starting_integration_value_ms = 100

        if self.monochrometer_mode_10:
            starting_gain_value = 16#512
            starting_integration_value_ms = 100#750

        if self.monochrometer_mode_11:
            starting_gain_value = 1#16#64
            starting_integration_value_ms = 100#750

        gain_index = gain_list.index(starting_gain_value)
        gain_value = active_sensor.set_gain(gain_index)

        target_intg_value_ms = starting_integration_value_ms
        intg_value_ms = min(integration_time_ms_list, key=lambda value:abs(value - target_intg_value_ms))
        integration_time_index = integration_time_ms_list.index(intg_value_ms)
        intg_value_ms = active_sensor.set_integration_time(integration_time_index)
        self.update_values()

        temporary_data_list = active_sensor.read()
        self.high_value = self.get_high_value(temporary_data_list, include_all)
        #print(self.high_value, gain_value, intg_value_ms)

        if self.high_value >= self.max_counts:
            saturated = True
            gain_index = 0
            integration_time_index = 0
            gain_value = active_sensor.set_gain(gain_index)
            intg_value_ms = active_sensor.set_integration_time(integration_time_index)
            temporary_data_list = active_sensor.read()
            self.high_value = self.get_high_value(temporary_data_list, include_all)
            self.update_values()
        print("after initial sat check",self.high_value)
        if self.high_value < 1000:
            target_gain_value = gain_value*2
            gain_value = min(gain_list, key=lambda value:abs(value - target_gain_value))
            gain_index = gain_list.index(gain_value)
            gain_value = active_sensor.set_gain(gain_index)

            target_intg_value_ms = intg_value_ms*2
            intg_value_ms = min(integration_time_ms_list, key=lambda value:abs(value - target_intg_value_ms))
            integration_time_index = integration_time_ms_list.index(intg_value_ms)
            intg_value_ms = active_sensor.set_integration_time(integration_time_index)

            temporary_data_list = active_sensor.read()
            self.high_value = self.get_high_value(temporary_data_list, include_all)

            self.update_values()
        print("after low check",self.high_value)
        #print(self.high_value, gain_value, intg_value_ms)
        if self.high_value < 1: self.high_value = 1
        multiplier = self.exposure_target_fraction_high * self.max_counts/ self.high_value
        print("multiplier", multiplier)
        last_gain_value = gain_value
        target_gain_value = last_gain_value * multiplier/2
        gain_value = min(gain_list, key=lambda value:abs(value - target_gain_value))
        gain_index = gain_list.index(gain_value)
        if gain_index >= len(gain_list)-1:
            maxed_out = True
            print("gain maxed out")
        last_intg_value_ms = intg_value_ms
        target_intg_value_ms = (last_intg_value_ms * multiplier) / (gain_value/last_gain_value)
        intg_value_ms = min(integration_time_ms_list, key=lambda value:abs(value - target_intg_value_ms))
        integration_time_index = integration_time_ms_list.index(intg_value_ms)

        gain_value = active_sensor.set_gain(gain_index)
        intg_value_ms = active_sensor.set_integration_time(integration_time_index)
        self.update_values()
        predicted_high = self.high_value *gain_value/last_gain_value *intg_value_ms/last_intg_value_ms
        print("predicted_high", predicted_high)
        if self.exposure_target_fraction_high > 0.75:
            temporary_data_list = active_sensor.read()
            self.high_value = self.get_high_value(temporary_data_list, include_all)
            print("after adjust",self.high_value)
            desat_cycles = 0
            while self.high_value >= self.max_counts:
                print("desaturating")
                time.sleep(.1)
                integration_time_index += -1
                if integration_time_index < 0 or desat_cycles>5:
                    integration_time_index = 0
                    gain_index += -1
                    gain_value = active_sensor.set_gain(gain_index)
                    print("drop gain, reset integration time high")
                    target_intg_value_ms = 1000
                    intg_value_ms = min(integration_time_ms_list, key=lambda value:abs(value - target_intg_value_ms))
                    integration_time_index = integration_time_ms_list.index(intg_value_ms)
                    desat_cycles = 0
                intg_value_ms = active_sensor.set_integration_time(integration_time_index)
                time.sleep(.1)
                temporary_data_list = active_sensor.read()
                self.high_value = self.get_high_value(temporary_data_list, include_all)
                self.instrument.handle_inputs()
                self.update_values()
                desat_cycles +=1

        if integration_time_index >= len(integration_time_ms_list)-1:
            maxed_out = True
            print( "integration time maxed out")
        #print(self.high_value, gain_value, intg_value_ms)
        self.update_values()
        return gain_value, intg_value_ms


    def get_high_value( self, data_list, include_all ):
        #print(data_list)
        #print(max(data_list))
        if include_all:
            high_value = max(data_list)
        else:
            for index in self.exclusion_indicies:
                del data_list[index]
            #print(data_list)
            high_value = max(data_list)
            #print(max(data_list))
        #self.stall()
        return high_value


    def measure(self):
        self.latest_data_list = self.spectral_sensors[self.sensor_wheel_position].read()
        if self.latest_data_list:
            self.high_value = max(self.latest_data_list)
        else:
            self.high_value = 1
        self.update_values()
        return self.latest_data_list



    def get_date_and_time(self):
        time_struture = self.precision_real_time_clock.datetime
        year = time_struture.tm_year
        month = time_struture.tm_mon
        day = time_struture.tm_mday
        hour = time_struture.tm_hour
        minute = time_struture.tm_min
        second = time_struture.tm_sec
        return "{}{:02d}{:02d}_{:02d}{:02d}{:02d}".format(year,month,day,hour,minute,second)



    def update_values( self ):
        try:
            self.bat.read()

            #print( self.filter_servo.duty_cycle, self.filter_wheel_angle_sensor.angle )
            timenow = self.precision_real_time_clock.datetime
            self.text_areas[0].text = "{}-{:02}-{:02}".format(timenow.tm_year,timenow.tm_mon, timenow.tm_mday)
            self.text_areas[1].text = "{:02}:{:02}:{:02}".format(timenow.tm_hour, timenow.tm_min,timenow.tm_sec)
            self.text_areas[3].text = "{}%".format(int(self.bat.percentage))
            self.text_areas[5].text = "{:3d}".format(self.instrument.batch_number)

            if self.instrument.vfs:
                if self.status_index == 2:
                    self.status_highlight.color_index = 2
                elif self.measuring:
                    self.status_index = 1
                    self.status_highlight.color_index = 3
                else:
                    self.status_index = 0
                    self.status_highlight.color_index = 5
            else:
                self.status_index = 4
                self.status_highlight.color_index = 2
            self.text_areas[6].text = self.status_list[self.status_index]
            #self.text_areas[7].text = " --"
            if self.auto_exposure:
                self.text_areas[8].text = "AUTO"
            else:
                self.text_areas[8].text = "MAN"
            if self.high_value:
                if self.monochrometer_mode_10 or self.monochrometer_mode_11:
                    self.exposure_quality = "{}".format(self.high_value)
                else:
                    if self.high_value > self.exposure_target_fraction_high * self.max_counts:
                        self.exposure_quality = "HIGH"
                    elif self.high_value > self.exposure_target_fraction_low * self.max_counts:
                        self.exposure_quality = "GOOD"
                    else:
                        self.exposure_quality = "LOW"
                percent_of_dynamic_range = int(100*self.high_value/self.max_counts)
                if percent_of_dynamic_range > 99:
                    self.exposure_quality = "SAT"
                    self.text_areas[12].text = "SA"
                    self.saturated = True
                else:
                    self.saturated = False
                    self.text_areas[12].text = "{}".format(percent_of_dynamic_range)
                self.text_areas[11].text = "{}".format(self.exposure_quality)
            else:
                self.text_areas[12].text = " -"
                self.text_areas[11].text = " -"
            if self.external_sensor_mode:
                self.text_areas[13].text = "Ext"
            else:
                self.text_areas[13].text = "{}".format(self.sensor_wheel_number)
                self.text_areas[14].text = "{}".format(len(self.spectral_sensors))
                if self.sensor_wheel_position_known:
                    self.text_areas[9].text = "{}".format(self.spectral_sensors[self.sensor_wheel_position].read_gain())
                    intg_ms = self.spectral_sensors[self.sensor_wheel_position].read_integration_time_ms()
                    if intg_ms <1000:
                        self.text_areas[10].text = "{}ms".format(int(intg_ms))
                    else:
                        self.text_areas[10].text = "{}s".format(round(intg_ms/1000),1)
                    self.text_areas[15].text = "{}".format(self.sensor_wheel_position)
                    self.text_areas[17].text = "{}".format(self.spectral_sensor_tracking_numbers[self.sensor_wheel_position])
                else:
                    self.text_areas[9].text = " -"
                    self.text_areas[10].text = " -"
                    self.text_areas[15].text = " -"
                    self.text_areas[17].text = " -"
                self.text_areas[16].text = self.spectral_sensors[self.sensor_wheel_position].pn
            if self.monochrometer_mode_10 or self.monochrometer_mode_11:
                self.text_areas[18].text = "{}nm".format( monochrometer_bandwidth_nm )
                self.text_areas[19].text = "{}nm".format( self.monochrometer_active_wavelength_nm )
                if self.monochrometer_set:
                    self.text_areas[20].text = "YES"
                else:
                    self.text_areas[20].text = "NO"
                self.text_areas[21].text = self.filter_text
            else:
                self.text_areas[18].text = "{}".format( self.filter_wheel_number )
                self.text_areas[19].text = "9" ### TBD"{}".format(len(self.filters))
                if self.filter_wheel_position_known:
                    self.text_areas[20].text = "{}".format(self.filter_wheel_position_labels[self.filter_wheel_position])
                    self.text_areas[21].text = self.filter_part_numbers[self.filter_wheel_position]
                    self.text_areas[22].text = self.filter_optical_value_abbreviations[self.filter_wheel_position]
                else:
                    self.text_areas[20].text = " -"
                    self.text_areas[21].text = " -"
                    self.text_areas[22].text = " -"
            if self.pause:
                self.text_areas[26].text = "pause"
            else:
                #if not self.measuring:
                self.text_areas[26].text = " --"
        except Exception as err:
            print( "update_values failed", err )

    def reset(self):
        self.cancel = True
        self.measuring = False
        self.auto_exposure = True
        self.go_to_sensor_position(0)
        self.go_to_filter_position(0)

    def action( self ):
        if self.instrument.encoder_increment != 0:
            if self.field_selected:
                if self.selection == 3:
                    self.auto_exposure = not self.auto_exposure
                if not self.auto_exposure and not self.external_sensor_mode:
                    active_sensor = self.spectral_sensors[self.sensor_wheel_position]
                    if self.selection == 4:
                        active_sensor.gain_index = (active_sensor.gain_index + self.instrument.encoder_increment) % len(active_sensor.gain_list)
                        active_sensor.set_gain()
                    if self.selection == 5:
                        active_sensor.integration_time_index = (active_sensor.integration_time_index + self.instrument.encoder_increment) % len(active_sensor.integration_time_ms_list)
                        active_sensor.set_integration_time()
                if not self.measuring:
                    if self.selection == 6 and not self.external_sensor_mode:
                        if self.monochrometer_mode_11:
                            self.sensor_wheel_position = (self.sensor_wheel_position + self.instrument.encoder_increment) % 10
                        elif self.monochrometer_mode_10:
                            self.sensor_wheel_position = (self.sensor_wheel_position + self.instrument.encoder_increment) % 13
                            self.sensor_wheel_position
                        else:
                            self.sensor_wheel_position = (self.sensor_wheel_position + self.instrument.encoder_increment) % len(self.spectral_sensors)
                        print("going to position:", self.sensor_wheel_position)
                        self.go_to_sensor_position()
                    if self.selection == 7:
                        if self.monochrometer_mode_10 or self.monochrometer_mode_11:
                            pass
                        else:
                            self.filter_wheel_position = (self.filter_wheel_position + self.instrument.encoder_increment) % 9
                            self.go_to_filter_position()
                else:
                    if False: #self.selection == 7:
                        if self.monochrometer_mode_10 or self.monochrometer_mode_11:
                            self.monochrometer_set = not self.monochrometer_set

            self.instrument.encoder_increment = 0
            self.update_values()

        if self.instrument.button_pressed:
            if self.selection == 0:
                pass#self.instrument.active_page_number = self.instrument.pages_dict["Main"]
            elif self.selection == 1:
                self.instrument.update_batch()
            elif self.selection == 2:
                self.reset()
            elif self.selection == 7:
                if self.monochrometer_mode_10 or self.monochrometer_mode_11:
                    self.monochrometer_set = not self.monochrometer_set
            elif self.selection == 8:
                if not self.measuring:
                    self.make_a_single_measurement()
            elif self.selection == 9:
                if self.pause:
                    self.pause = False
                if not self.measuring:
                    if self.monochrometer_mode_10 or self.monochrometer_mode_11:
                        self.run_monochrometer_sequence()
                    else:
                        self.run_measurement_sequence()
            elif self.selection == 10:
                if self.monochrometer_mode_10 or self.monochrometer_mode_11:
                    self.monochrometer_active_wavelength_nm += - self.monochrometer_wavelength_step_nm
                else:
                    self.pause = True
            elif self.selection == 11:
                self.graph_group.hidden = not self.graph_group.hidden
                if not self.graph_group.hidden:
                    self.plot()
            else:
                self.field_selected = not self.field_selected
                if self.selection == 3:
                    if self.field_selected:
                        self.value_areas[3].color_index = self.field_selected_color_index
                    else:
                        self.value_areas[3].color_index = self.field_not_selected_color_index
                if self.auto_exposure:
                    exposure_control_color_index = self.field_greyed_index
                else:
                   exposure_control_color_index =  self.field_selected_color_index
                if self.selection == 4:
                    if self.field_selected:
                        self.value_areas[4].color_index = exposure_control_color_index
                    else:
                        self.value_areas[4].color_index = self.field_not_selected_color_index
                if self.selection == 5:
                    if self.field_selected:
                        self.value_areas[5].color_index = exposure_control_color_index
                    else:
                        self.value_areas[5].color_index = self.field_not_selected_color_index

                if self.measuring and not self.monochrometer_mode_10 and not self.monochrometer_mode_11:
                    position_control_color_index = self.field_greyed_index
                else:
                    position_control_color_index = self.field_selected_color_index
                if self.selection == 6:
                    if self.field_selected:
                        self.value_areas[6].color_index = position_control_color_index
                    else:
                        self.value_areas[6].color_index = self.field_not_selected_color_index
                if self.selection == 7:
                    if self.field_selected:
                        self.value_areas[7].color_index = position_control_color_index
                    else:
                        self.value_areas[7].color_index = self.field_not_selected_color_index
            self.instrument.button_pressed = False
            self.update_values()



    def go_to_sensor_position( self, position = None):
        dwell = 0.06
        self.sensor_wheel_position_known = True
        self.text_areas[15].text = " -"
        if position is None:
            position = self.sensor_wheel_position
        position_limit = len(self.spectral_sensors)-1
        if position < position_limit:
            self.sensor_servo.duty_cycle = self.sensor_wheel_waypoints[position]
        else:
            self.sensor_servo.duty_cycle = self.sensor_wheel_waypoints[position-1]
        time.sleep(0.6)
        sensor_wheel_angle = self.sensor_wheel_angle_sensor.angle
        if position == position_limit:
            while sensor_wheel_angle > self.magnetic_angle_values[position]+self.angle_offsets[position]:
                self.sensor_servo.duty_cycle = self.sensor_servo.duty_cycle - 16
                time.sleep(dwell)
                sensor_wheel_angle = self.sensor_wheel_angle_sensor.angle
                #print( self.sensor_servo.duty_cycle, sensor_wheel_angle )
        else:
            while sensor_wheel_angle < self.magnetic_angle_values[position]+self.angle_offsets[position]:
                self.sensor_servo.duty_cycle = self.sensor_servo.duty_cycle + 16
                time.sleep(dwell)
                sensor_wheel_angle = self.sensor_wheel_angle_sensor.angle
                #print( self.sensor_servo.duty_cycle, sensor_wheel_angle )
        self.sensor_servo.duty_cycle = 0
        self.sensor_wheel_position = position
        self.text_areas[15].text = "{}".format(self.sensor_wheel_position)
        return position


    def go_to_filter_position( self, position = None):
        dwell = 0.06
        self.filter_wheel_position_known = True
        self.text_areas[20].text = " -"
        if position is None:
            position = self.filter_wheel_position
        if position != 8:
            self.filter_servo.duty_cycle = self.filter_wheel_waypoints[position]
        else:
            self.filter_servo.duty_cycle = self.filter_wheel_waypoints[position-1]
        time.sleep(0.4)
        filter_wheel_angle = self.filter_wheel_angle_sensor.angle
        if position == 8:
            while filter_wheel_angle > self.filter_wheel_magnetic_angle_values[position]+self.filter_wheel_angle_offsets[position]:
                self.filter_servo.duty_cycle = self.filter_servo.duty_cycle - 16
                time.sleep(dwell)
                filter_wheel_angle = self.filter_wheel_angle_sensor.angle
                #print( self.filter_servo.duty_cycle, filter_wheel_angle )
        else:
            while filter_wheel_angle < self.filter_wheel_magnetic_angle_values[position]+self.filter_wheel_angle_offsets[position]:
                self.filter_servo.duty_cycle = self.filter_servo.duty_cycle + 16
                time.sleep(dwell)
                filter_wheel_angle = self.filter_wheel_angle_sensor.angle
                #print( self.filter_servo.duty_cycle, filter_wheel_angle )
        self.filter_servo.duty_cycle = 0
        self.filter_wheel_position = position
        self.text_areas[20].text = "{}".format(self.filter_wheel_position_labels[self.filter_wheel_position])
        return position

    def make_group( self ):
        self.group = displayio.Group()
        background = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=320, height=240, x=0, y=0)
        self.group.append( background )

        line_spacing = 43
        start_x = 1
        line_y = 2
        select_width = 4
        border_width = 2
        height_1 = 10
        offset_1 = 6
        height_2 = 32
        offset_2 = 9
        self.selection_rectangles = []
        self.value_areas = []
        self.text_areas = []

        line_values = ["YYYY-MM-DD", "HH:MM:SS", "Main"]
        line_selectable = [ False, False, True ]
        line_widths = [134,115,68]
        x = start_x
        for index in range(0, len(line_values)):
            if line_selectable[index]:
                selection_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index],
                                                                    height=height_2, x=x, y=line_y)
                selection_rectangle.hidden = True
                self.group.append(selection_rectangle)
                self.selection_rectangles.append(selection_rectangle)

                border_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index]-2*(select_width-border_width),
                                                                    height=height_2-2*(select_width-border_width), x=x+select_width-border_width, y=line_y+select_width-border_width)
                self.group.append(border_rectangle)

                self.area_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=line_widths[index]-2*select_width,
                                                            height=height_2-2*select_width, x=x+select_width, y=line_y+select_width)
                self.group.append(self.area_rectangle)
                self.value_areas.append(self.area_rectangle)

            text_group = displayio.Group(scale=2, x=x+offset_2, y=line_y+int(height_2/2))
            self.text_area = label.Label(terminalio.FONT, text=line_values[index], color=self.palette[0])
            self.text_areas.append(self.text_area)
            text_group.append(self.text_area)
            self.group.append(text_group)

            x += line_widths[index]

        self.selection_rectangles[-1].hidden = False


        line_y += line_spacing - height_1
        batch_highlight = vectorio.Rectangle(pixel_shader=self.palette, color_index=12, width=56-2*select_width,
                                                            height=height_2-2*select_width, x=98, y=line_y+height_1+select_width)
        self.group.append(batch_highlight)
        self.status_highlight = vectorio.Rectangle(pixel_shader=self.palette, color_index=5, width=54-2*select_width+14,
                                                            height=height_2-2*select_width, x=154, y=line_y+height_1+select_width)
        self.group.append(self.status_highlight)
        line_names = ["battery", "inc", "  batch", "status", "   override" ]
        line_values = ["---","B+","---", "----", " RESET"] #SELF-TS #RESET #_STOP_
        line_selectable = [ False, True, False, False, True ]
        line_widths = [54,38,56,70,100]
        x = start_x
        for index in range(0, len(line_names)):
            text_group = displayio.Group(scale=1, x=x+offset_1, y=line_y+int(height_1/2))
            text_area = label.Label(terminalio.FONT, text=line_names[index], color=self.palette[0])
            text_group.append(text_area)
            self.group.append(text_group)
            if line_selectable[index]:
                selection_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index],
                                                                    height=height_2, x=x, y=line_y+height_1)
                selection_rectangle.hidden = True
                self.group.append(selection_rectangle)
                self.selection_rectangles.append(selection_rectangle)
                border_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index]-2*(select_width-border_width),
                                                                    height=height_2-2*(select_width-border_width), x=x+select_width-border_width, y=line_y+height_1+select_width-border_width)
                self.group.append(border_rectangle)
                self.area_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index]-2*select_width,
                                                            height=height_2-2*select_width, x=x+select_width, y=line_y+height_1+select_width)
                self.group.append(self.area_rectangle)
                self.value_areas.append(self.area_rectangle)
            text_group = displayio.Group(scale=2, x=x+offset_2, y=line_y+height_1 +int(height_2/2))
            self.text_area = label.Label(terminalio.FONT, text=line_values[index], color=self.palette[0])
            self.text_areas.append(self.text_area)
            text_group.append(self.text_area)
            self.group.append(text_group)
            x += line_widths[index]


        self.value_areas[-2].color_index = 12
        self.value_areas[-1].color_index = 9

        line_y += line_spacing
        line_names = ["control", "gain", "integration", " exposure", "%DR" ]
        line_values = [" - "," - "," - ", " - ", "-"] #AUTO #MAN // #SAT #OVER #UNDER #GOOD
        line_selectable = [ True, True, True, False, False ]
        line_widths = [68,68,77,68,36]
        x = start_x
        for index in range(0, len(line_names)):
            text_group = displayio.Group(scale=1, x=x+offset_1, y=line_y+int(height_1/2))
            text_area = label.Label(terminalio.FONT, text=line_names[index], color=self.palette[0])
            text_group.append(text_area)
            self.group.append(text_group)
            if line_selectable[index]:
                selection_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index],
                                                                    height=height_2, x=x, y=line_y+height_1)
                selection_rectangle.hidden = True
                self.group.append(selection_rectangle)
                self.selection_rectangles.append(selection_rectangle)
                border_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index]-2*(select_width-border_width),
                                                                    height=height_2-2*(select_width-border_width), x=x+select_width-border_width, y=line_y+height_1+select_width-border_width)
                self.group.append(border_rectangle)
                self.area_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=line_widths[index]-2*select_width,
                                                            height=height_2-2*select_width, x=x+select_width, y=line_y+height_1+select_width)
                self.group.append(self.area_rectangle)
                self.value_areas.append(self.area_rectangle)
            text_group = displayio.Group(scale=2, x=x+offset_2, y=line_y+height_1 +int(height_2/2))
            self.text_area = label.Label(terminalio.FONT, text=line_values[index], color=self.palette[0])
            self.text_areas.append(self.text_area)
            text_group.append(self.text_area)
            self.group.append(text_group)
            x += line_widths[index]

        line_y += line_spacing
        line_names = ["wheel", "sensors", "position", " part number", "tracking"]
        line_values = ["", "",""," --", " - "]
        line_selectable = [ False, False, True, False, False ]
        line_widths = [44,50,56,100,60]
        x = start_x
        for index in range(0, len(line_names)):
            text_group = displayio.Group(scale=1, x=x+offset_1, y=line_y+int(height_1/2))
            text_area = label.Label(terminalio.FONT, text=line_names[index], color=self.palette[0])
            text_group.append(text_area)
            self.group.append(text_group)
            if line_selectable[index]:
                selection_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index],
                                                                    height=height_2, x=x, y=line_y+height_1)
                selection_rectangle.hidden = True
                self.group.append(selection_rectangle)
                self.selection_rectangles.append(selection_rectangle)
                border_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index]-2*(select_width-border_width),
                                                                    height=height_2-2*(select_width-border_width), x=x+select_width-border_width, y=line_y+height_1+select_width-border_width)
                self.group.append(border_rectangle)
                self.area_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=line_widths[index]-2*select_width,
                                                            height=height_2-2*select_width, x=x+select_width, y=line_y+height_1+select_width)
                self.group.append(self.area_rectangle)
                self.value_areas.append(self.area_rectangle)
            text_group = displayio.Group(scale=2, x=x+offset_2, y=line_y+height_1 +int(height_2/2))
            self.text_area = label.Label(terminalio.FONT, text=line_values[index], color=self.palette[0])
            self.text_areas.append(self.text_area)
            text_group.append(self.text_area)
            self.group.append(text_group)
            x += line_widths[index]

        line_y += line_spacing
        line_names = ["wheel", "filters", "position", " part number", "value"]
        line_widths = [44,50,56,76,80]
        line_values = ["-", "-","-","-", "-"]
        if self.monochrometer_mode_10 or self.monochrometer_mode_11:
            line_names = ["REQ BW", "REQ PEAK", "MC SET", "", ""]
            line_widths = [60,90,56,40,40]
            line_values = ["-", "-","-","", ""]

        line_selectable = [ False, False, True, False, False ]

        x = start_x
        for index in range(0, len(line_names)):
            text_group = displayio.Group(scale=1, x=x+offset_1, y=line_y+int(height_1/2))
            text_area = label.Label(terminalio.FONT, text=line_names[index], color=self.palette[0])
            text_group.append(text_area)
            self.group.append(text_group)
            if line_selectable[index]:
                selection_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index],
                                                                    height=height_2, x=x, y=line_y+height_1)
                selection_rectangle.hidden = True
                self.group.append(selection_rectangle)
                self.selection_rectangles.append(selection_rectangle)
                border_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index]-2*(select_width-border_width),
                                                                    height=height_2-2*(select_width-border_width), x=x+select_width-border_width, y=line_y+height_1+select_width-border_width)
                self.group.append(border_rectangle)
                self.area_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=line_widths[index]-2*select_width,
                                                            height=height_2-2*select_width, x=x+select_width, y=line_y+height_1+select_width)
                self.group.append(self.area_rectangle)
                self.value_areas.append(self.area_rectangle)
            text_group = displayio.Group(scale=2, x=x+offset_2, y=line_y+height_1 +int(height_2/2))
            self.text_area = label.Label(terminalio.FONT, text=line_values[index], color=self.palette[0])
            self.text_areas.append(self.text_area)
            text_group.append(self.text_area)
            self.group.append(text_group)
            x += line_widths[index]

        line_y += line_spacing - height_1
        line_names = ["", "", "", "", ""]
        line_values = ["ONE", "RUN","PAUSE"," -- ", "PLOT"] #ready
        if self.monochrometer_mode_10 or self.monochrometer_mode_11:
            line_values = ["ONE", "RUN", "BACK", " -- ", "PLOT"]
        line_selectable = [ True, True, True, False, True ]
        line_widths = [50,52,74,78,62]
        x = start_x
        for index in range(0, len(line_names)):
            text_group = displayio.Group(scale=1, x=x+offset_1, y=line_y+int(height_1/2))
            text_area = label.Label(terminalio.FONT, text=line_names[index], color=self.palette[0])
            text_group.append(text_area)
            self.group.append(text_group)
            if line_selectable[index]:
                selection_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index],
                                                                    height=height_2, x=x, y=line_y+height_1)
                selection_rectangle.hidden = True
                self.group.append(selection_rectangle)
                self.selection_rectangles.append(selection_rectangle)
                border_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=line_widths[index]-2*(select_width-border_width),
                                                                    height=height_2-2*(select_width-border_width), x=x+select_width-border_width, y=line_y+height_1+select_width-border_width)
                self.group.append(border_rectangle)
                self.area_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=line_widths[index]-2*select_width,
                                                            height=height_2-2*select_width, x=x+select_width, y=line_y+height_1+select_width)
                self.group.append(self.area_rectangle)
                self.value_areas.append(self.area_rectangle)
            text_group = displayio.Group(scale=2, x=x+offset_2, y=line_y+height_1 +int(height_2/2))
            self.text_area = label.Label(terminalio.FONT, text=line_values[index], color=self.palette[0])
            self.text_areas.append(self.text_area)
            text_group.append(self.text_area)
            self.group.append(text_group)
            x += line_widths[index]
        self.selection_count = len( self.selection_rectangles )

        #graph group

        self.graph_group = displayio.Group()
        self.graph_border = vectorio.Rectangle(pixel_shader=self.palette, color_index=0, width=280+8, height=200, x=20-4, y=42-4)
        self.graph_group.append(self.graph_border)
        self.graph_rectangle = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=280, height=200-8, x=20, y=42)
        self.graph_group.append(self.graph_rectangle)
        self.graph_group.hidden = True

        self.ybottom_pix = 240-8-20
        self.ytop_pix = 72

        plot_title_group = displayio.Group(scale=2, x=80, y=54)
        self.plot_title_area = label.Label(terminalio.FONT, text="filter  xx%dr", color=self.palette[0])
        plot_title_group.append(self.plot_title_area)
        self.graph_group.append(plot_title_group)

        y_units_group = displayio.Group(scale=1, x=26, y=50)
        y_units_area = label.Label(terminalio.FONT, text="counts", color=self.palette[0])
        y_units_group.append(y_units_area)
        self.graph_group.append(y_units_group)

        y_max_group = displayio.Group(scale=1, x=26, y=68)
        self.y_max_area = label.Label(terminalio.FONT, text="65535", color=self.palette[0])
        y_max_group.append(self.y_max_area)
        self.graph_group.append(y_max_group)

        y_min_group = displayio.Group(scale=1, x=26, y=self.ybottom_pix)
        self.y_min_area = label.Label(terminalio.FONT, text="0", color=self.palette[0])
        y_min_group.append(self.y_min_area)
        self.graph_group.append(y_min_group)

        x_units_group = displayio.Group(scale=1, x=26, y=self.ybottom_pix+14)
        x_units_area = label.Label(terminalio.FONT, text="nm", color=self.palette[0])
        x_units_group.append(x_units_area)
        self.graph_group.append(x_units_group)

        point_radius = 6

        xleft_pix = 64
        xright_pix = 320-30-30
        xspan_pix = xright_pix - xleft_pix

        x_axis_pix = 4
        self.x_axis = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=xright_pix-xleft_pix, height=x_axis_pix, x=xleft_pix, y=self.ybottom_pix-int(x_axis_pix/2))
        self.graph_group.append(self.x_axis)

        if not self.external_sensor_mode:
            if self.monochrometer_mode_10 or self.monochrometer_mode_11:
                plot_xvalues = self.spectral_sensors[-1].wavelength_bands_nm
            else:
                plot_xvalues = self.spectral_sensors[0].wavelength_bands_nm
            plot_xmax = max(plot_xvalues)
            plot_xmin = min(plot_xvalues)
            plot_xspan = plot_xmax - plot_xmin
            self.plot_xpix = []

            for xvalue in plot_xvalues:
                self.plot_xpix.append(int((xspan_pix*(xvalue-plot_xmin)/plot_xspan)+xleft_pix))
            #print(plot_xpix)
            self.shading_points = []
            for xpix in self.plot_xpix:
                self.shading_points.append((xpix, 0))

            self.shading = vectorio.Polygon(pixel_shader=self.palette, color_index=8,points=self.shading_points)
            self.graph_group.append(self.shading)

            self.plot_points=[]
            for xpix in self.plot_xpix:
                circle = vectorio.Circle(pixel_shader=self.palette, color_index=9, radius = point_radius, x=xpix, y=self.ybottom_pix)
                self.plot_points.append(circle)
                self.graph_group.append(circle)
            color_index_list = [25,26,28,29,31,32,33,35]
            for index in range( 0, len(self.plot_points)):
                self.plot_points[index].color_index = 0#color_index_list[index]
                x_value_group = displayio.Group(scale=1, x=self.plot_xpix[index]-8, y=self.ybottom_pix+14)
                x_value_area = label.Label(terminalio.FONT, text="{}".format(plot_xvalues[index]), color=self.palette[0])
                if (index < 1) or (index%3==0):
                    x_value_group.append(x_value_area)
                    self.graph_group.append(x_value_group)

            self.group.append(self.graph_group)

        return self.group

    def update_selection( self ):
        self.selection_rectangles[self.last_selection].hidden = True
        self.selection_rectangles[self.selection].hidden = False

    def hide_all_selections( self ):
        for item in self.selection_rectangles:
            if item.hidden == False:
                item.hidden = True

    def sync_system_clock(self):
        try:
            system_clock = rtc.RTC()
            system_clock.datetime = self.precision_real_time_clock.datetime
            print( "system clock synchronized to precision hardware clock" )
        except:
            print( "failed to synchronize system clock to precision hardware clock" )

    def plot(self):
        #print("update the plot")
        self.plot_register = self.latest_data_list
        self.plot_active = True
        #print("register contents")
        #print(self.plot_register)
        #print("wavelengths")
        #print(self.spectral_sensors[0].wavelength_bands_nm)
        plot_yvalues = self.plot_register
        plot_ymax = max(plot_yvalues)
        dr=int(100*plot_ymax/65535)
        plot_ymin = 0 #min(plot_yvalues)
        plot_yspan = plot_ymax - plot_ymin
        #print("ymax:",plot_ymax," ymin:", plot_ymin, " yspan:",plot_yspan)
        if dr >99:
            self.plot_title_area.text = "SATURATED"
        else:
            self.plot_title_area.text = "S{}:{} {}% dr".format(self.sensor_wheel_position, self.filter_optical_value_abbreviations[self.filter_wheel_position],dr)
        self.y_max_area.text = "{}".format(plot_ymax)
        self.y_min_area.text = "{}".format(plot_ymin)
        yspan_pix = self.ybottom_pix - self.ytop_pix
        if plot_yspan < 1:
            plot_yspan = 1
        pix_per_val = yspan_pix/ plot_yspan
        y_pix = []
        for index in range (0, len(plot_yvalues)):
            y_pix.append(self.ytop_pix + yspan_pix - int((plot_yvalues[index]-plot_ymin)*pix_per_val))

        shading_points = []
        shading_points.append((self.plot_xpix[-1], self.ytop_pix + yspan_pix))
        shading_points.append((self.plot_xpix[0], self.ytop_pix + yspan_pix))
        #print("len(self.plot_xpix) = ",len(self.plot_xpix))
        #print("y_pix", y_pix)
        #print("self.plot_points",self.plot_points)
        for index in range (0, len(self.plot_xpix)):
            self.plot_points[index].y = y_pix[index]
            shading_points.append((self.plot_xpix[index], y_pix[index]))
        self.shading.points=shading_points

    def write_line(self, line ):
        try:
            self.onboard_neopixel.fill(devicem_neopixel.GREEN)
            with open( "/sd/{}".format( self.filename ), "a" ) as f:
                f.write( "{}".format(line) )
                f.write( "\n" )
            self.onboard_neopixel.fill(devicem_neopixel.OFF)
            return True
        except Exception as err:
            print( "failed to write to file: ", err )
            self.instrument.vfs = False
            return False

    def stall(self):
        print("intentionally stalled, press return to continue")
        input_string = False
        while input_string == False:
            input_string = input().strip()

class Calibration_Missing_Page( Page ):
    def __init__( self, instrument ):
        super().__init__()
        self.page_name = "Calibration"
        self.instrument = instrument
        self.palette = instrument.palette
        self.selection = 0
        self.selection_count = 0
        self.field_selected = False
    def make_group( self ):
        self.group = displayio.Group()
        status_background = vectorio.Rectangle( pixel_shader=self.palette, color_index = 9, width=320, height=240, x=0, y=0 )
        self.group.append( status_background )
        text_spacing_y = 28
        status_title_group = displayio.Group(scale=2, x=10, y=18)
        status_title_text = "Calibration not available"
        status_title_text_area = label.Label(terminalio.FONT, text=status_title_text, color=self.palette[0])
        status_title_group.append(status_title_text_area)
        self.group.append(status_title_group)

        text_group = displayio.Group(scale=2, x=10, y=18+text_spacing_y)
        text = "connect TBD"
        text_area = label.Label(terminalio.FONT, text=text, color=self.palette[0])
        text_group.append(text_area)
        self.group.append(text_group)

        text_group = displayio.Group(scale=2, x=10, y=18+2*text_spacing_y)
        text = "and restart"
        text_area = label.Label(terminalio.FONT, text=text, color=self.palette[0])
        text_group.append(text_area)
        self.group.append(text_group)


        # RETURN
        select_width = 4
        return_height = 28
        return_select_y = 240 - 4 - 2 - return_height - select_width
        return_select_height = return_height + 2*select_width
        return_y = return_select_y + select_width
        return_text_y = return_y + 12
        return_select_width = 100
        return_select_x = 320 - 4 - return_select_width
        return_x = return_select_x + select_width
        self.return_select = vectorio.Rectangle(pixel_shader=self.palette, color_index=9, width=return_select_width, height=return_select_height, x=return_select_x, y=return_select_y)
        self.group.append( self.return_select )
        #self.return_select.hidden = True
        return_control_width = return_select_width - 2 * select_width
        self.return_color = vectorio.Rectangle(pixel_shader=self.palette, color_index=19, width=return_control_width, height=return_height, x=return_x, y=return_y)
        self.group.append( self.return_color )
        return_text_x = return_x + 10
        return_group = displayio.Group(scale=2, x=return_text_x, y=return_text_y)
        return_text = "RETURN"
        self.return_text_area = label.Label(terminalio.FONT, text=return_text, color=self.palette[0])
        return_group.append(self.return_text_area)
        self.group.append(return_group)
        return self.group
    def hide_all_selections( self ):
        pass
    def action( self ):
        self.instrument.active_page_number = self.instrument.pages_dict["Main"]
    def update_selection( self ):
        pass
    def update_plot( self ):
        pass






def make_calibration_missing_page( instrument ):
    instrument.welcome_page.announce( "make_calibration_missing_page" )
    page = Calibration_Missing_Page( instrument )
    group = page.make_group()
    page.hide()
    instrument.main_display_group.append( group )
    instrument.pages_list.append( page )
    return page




def make_calibration_page( instrument, onboard_neopixel ):
    instrument.welcome_page.announce( "make_calibration_page" )
    page = Calibration_Page( instrument, onboard_neopixel )
    group = page.make_group()
    page.hide()
    instrument.main_display_group.append( group )
    instrument.pages_list.append( page )
    return page
