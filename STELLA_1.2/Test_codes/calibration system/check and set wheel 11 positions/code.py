# STELLA-1.2 hybrid wheel 10 positions setter


import time
import board
import busio
import adafruit_tca9548a
import adafruit_as5600
import adafruit_ds3231
from adafruit_pca9685 import PCA9685
import rotaryio
from software_modules import devicem_rotary_encoder

def main():

    sensor_wheel = 10

    rotary_encoder = devicem_rotary_encoder.initialize_rotary_encoder( pin_a = board.A3, pin_b = board.A4, pin_button = board.A2 )
    encoder_increment = 0
    button_pressed = False

    i2c_bus = busio.I2C(board.SCL, board.SDA)
    pca = PCA9685(i2c_bus)
    pca.frequency = 60

    mux_8_to_1 = adafruit_tca9548a.TCA9548A(i2c_bus, address = 0x72)

    sensor_servo = pca.channels[15]
    sensor_wheel_angle_sensor = adafruit_as5600.AS5600(mux_8_to_1[0])
    print( "angle =", sensor_wheel_angle_sensor.angle )

    sensor_servo.duty_cycle = 0
    value = 5800

    if sensor_wheel == 10:
        from configuration_files import cal_lookup_wheel_10
        magnetic_angle_values = getattr(cal_lookup_wheel_10, "magnetic_angle_values", False)
        angle_offsets = getattr(cal_lookup_wheel_10, "magnetic_angle_offsets", False)
        servo_position_values = getattr(cal_lookup_wheel_10, "servo_position_values", False)
        spectral_sensor_tracking_numbers = getattr(cal_lookup_wheel_10, "tracking_numbers", False)
    else:
        print("sensor wheel not known")
    print( "magnetic_angle_values", magnetic_angle_values)
    print( "magnetic_angle_offsets", angle_offsets)
    print( "servo_position_values", servo_position_values)
    sensor_wheel_waypoints = []
    for index in range (0, len(servo_position_values)-1):
        sensor_wheel_waypoints.append(int((servo_position_values[index]+servo_position_values[index+1])/2))
    print( "sensor_wheel_waypoints", sensor_wheel_waypoints)
    dwell = 0.06 #0.07
    position = 0
    rotary_encoder.encoder_flag = True
    first_check = False #True
    while True:
        rotary_encoder.read_encoder()
        if rotary_encoder.encoder_flag:
            encoder_increment = rotary_encoder.last_value
            position = (position + encoder_increment) % 13
            encoder_increment = 0
            rotary_encoder.encoder_flag = False
            print()
            print("position", position)
            if first_check:
                sensor_servo.duty_cycle =  servo_position_values[position]
                time.sleep(1.5)
            else:
                if position < 12:
                    sensor_servo.duty_cycle =  sensor_wheel_waypoints[position]
                else:
                    sensor_servo.duty_cycle =  sensor_wheel_waypoints[position-1]
                time.sleep(0.15)#(0.6)
                sensor_wheel_angle = sensor_wheel_angle_sensor.angle
                if position == 12:
                    while sensor_wheel_angle >  magnetic_angle_values[position]+ angle_offsets[position]:
                        sensor_servo.duty_cycle =  sensor_servo.duty_cycle - 16
                        time.sleep(dwell)
                        sensor_wheel_angle =  sensor_wheel_angle_sensor.angle
                else:
                    while sensor_wheel_angle <  magnetic_angle_values[position]+ angle_offsets[position]:
                        sensor_servo.duty_cycle =  sensor_servo.duty_cycle + 16
                        time.sleep(dwell)
                        sensor_wheel_angle =  sensor_wheel_angle_sensor.angle
                        #print(  sensor_servo.duty_cycle, sensor_wheel_angle )
            sensor_servo.duty_cycle = 0
            print( "wheel angle reading:", sensor_wheel_angle_sensor.angle )
        last_angle = sensor_wheel_angle_sensor.angle
        time.sleep(0.1)
        angle = sensor_wheel_angle_sensor.angle
        angle_difference = last_angle - angle
        if angle_difference != 0:
            pass
            print( angle - magnetic_angle_values[position], end =", " )

    sensor_servo.duty_cycle = 0

    pca.deinit()
    print("done")


main()
