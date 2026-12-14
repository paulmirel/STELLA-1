SOFTWARE_VERSION_NUMBER = "1.0"
DEVICE_TYPE = "null_spectral_sensor"
# Copyright NASA 2026
# Author Paul Mirel

from .classm_device import Device


def initialize_null_spectrometer( instrument ):
    null_spectrometer = False
    #try:
    null_spectrometer = Null_Spectrometer( instrument )
    instrument.welcome_page.announce( "initialize_null_spectrometer" )
    instrument.spectral_sensors_present.append( null_spectrometer )
    #except Exception as err:
    #print(err)
    return null_spectrometer


def initialize_spectral_channel( name, sensor_unit, index ):
    #try:
    spectral_channel = Spectral_Channel( name, sensor_unit, index)
    sensor_unit.instrument.welcome_page.announce( "initialize_spectral_channel {}".format( name ) )
    sensor_unit.instrument.sensors_present.append( spectral_channel )
    return spectral_channel


class Spectral_Channel( Device ):
    def __init__( self, name, sensor_unit, index ):
        #super().__init__(name=name, sensor_group=sensor_group )
        super().__init__(name = name, pn = "ASD", address = 0x00, swob = sensor_unit )
        self.sensor_unit = sensor_unit
        self.index = index
        self.parameters = [ "wavelength_nm", "gain", "int_time_ms", "counts", "ct_per_s_nm", "irradiance", "bandwidth_nm", "chip_temp_C"]
        self.wavelength_nm = [0]
        self.bandwidth_nm = [0]
        self.values = [ self.wavelength_nm,
                        0,
                        0,
                        0,
                        0,
                        0,
                        self.bandwidth_nm,
                        0]

    def get_wavelength( self ):
        return self.wavelength_nm
    def get_plot_values( self ):
        return (self.values[3],self.values[4],self.values[5],self.values[6])


    def read(self):
        raw = 0
        gain = 0
        int_time_ms = 0
        bandwidth_nm = 0
        normal_ct_per_s_nm = 0
        irradiance = 0
        chip_temp_C = 0
        self.values = [self.wavelength_nm,
                        gain,
                        int_time_ms,
                        raw,
                        normal_ct_per_s_nm,
                        irradiance,
                        bandwidth_nm,
                        chip_temp_C]

    def log(self):
        log = "{}, {}".format( self.name, self.pn )
        for index in range (0, len(self.parameters)):
            log = log + ", {}, {}".format( self.parameters[index], self.values[index])
        return log

    def printlog(self):
        print( self.log())

class Null_Spectrometer( Device ):
    def __init__( self, instrument, alt_bus = None ):
        super().__init__(name = "null_spectrometer", pn = "ASD", address = 0x00, swob = True)
        self.instrument = instrument
        self.choice_label = "null"
        self.wavelength_bands_nm = 0
        self.bandwidths_nm = 0
        self.chip_number = 0
        self.irradiance =0
        self.gain_list = 0
        self.gain_index = 0
        self.integration_time_ms_list = 0
        self.integration_time_number_of_choices = 0
        self.integration_time_index = 0
        self.lamp_selection_list = ["null"]
        self.current_index = 0
        self.lamp_current_mA_list = 0
        self.data_counts =0

    def make_spectral_channels( self ):
        index = 0
        for item in self.wavelength_bands_nm:
            name = "{}nm_channel".format(item)
            spectral_channel = initialize_spectral_channel( name, self, index )
            index += 1

    def read(self):
        try:
            self.raw =0
            self.data_counts = []
            for item in self.raw:
                self.data_counts.append(item)
            return self.data_counts
        except Exception as err:
            print("sensor read timeout", err)
            return False


    def get_max_min_counts( self ):
        self.max_counts = 0
        self.min_counts = 0
        return self.max_counts, self.min_counts

    def set_gain(self, index = None):
        return 0

    def read_gain(self):
        return 0

    def set_integration_time( self, index = None ):
        return 0

    def read_integration_time_ms(self):
        return 0
    def lamp_on(self):
        pass
    def lamp_off(self):
        pass
    def blink( self, duration ):
        pass
    def set_lamp_current_mA( self, current_index, lamp_index=None ):
        return 0

