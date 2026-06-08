"""
Step 1: open the CH341A bridge and scan the I2C bus.

Expected: PCA9685 at 0x40 (default address — adjustable via A0..A5 jumpers on board).
"""

from ch341 import CH341, I2C_SPEED_STD_100K


def main() -> None:
    print("Opening CH341A...")
    with CH341(index=0) as dev:
        print("  device opened OK")

        dev.set_i2c_speed(I2C_SPEED_STD_100K)
        print("  I2C speed set to 100 kHz")

        print("\nScanning I2C bus 0x03..0x77...")
        found = dev.scan()
        if not found:
            print("  no devices answered.")
            print("  check power: PCA9685 needs +5V on VCC AND external V+ on the green terminal")
            return

        for addr in found:
            note = ""
            if addr == 0x40:
                note = "  <- looks like PCA9685 (default)"
            elif 0x40 <= addr <= 0x7F:
                note = "  <- could be PCA9685 with custom address"
            print(f"  0x{addr:02X}{note}")


if __name__ == "__main__":
    main()
