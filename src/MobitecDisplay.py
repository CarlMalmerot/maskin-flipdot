from time import sleep  # Only used for dvd screensaver and examples
import serial

class MobitecDisplay:
    """
    MobitecDisplay is a class that creates display objects, in order 
    to easily communicate with displays using Mobitec's network protocol.
    Attributes:
        address (byte): Hardware address of the display controller.
        width (byte): Horizontal resolution of the display.
        height (byte): Vertical resolution of the display.
        position (dict): Stores position for text placement.
        font (byte): Internal font code to send with the text.
        image_buffer (list of dicts): Stores image data before sending to display.
        text_buffer (list of dicts): Stores Text objects before sending to display.
    Text information is stored as a dict with these keys:
        "string" (string): Text string to be written.
        "font" (byte): What font to use.
        "offset_x" (byte): Horizontal offset of text.
        "offset_y" (byte): Vertical offset of text.
    """
    
    def __init__(self, port, address, width, height):
        """Makes a display object."""
        self.port = port
        self.address = address
        self.width = width
        self.height = height
        self.position = {
            "x": 0,
            "y": 0
        }
        self.image_buffer = []
        self.text_buffer = []
        self.full_bm = []   # A full 112x16 bitmap to add to
        
    def _create_packet(self):
        """Serializes all data and generates a complete Mobitec packet."""
        packet = bytearray()
        packet.append(0xff) # Start byte
        header = self._packet_header()
        packet.extend(header)
        for text in self.text_buffer:
            text_code = self._text_to_mp(text)
            packet.extend(text_code)
        for image, pos_x, pos_y in self.image_buffer:
            image_code = self._bitmap_to_mp(image, pos_x, pos_y)
            packet.extend(image_code)
        check_sum_byte = self._calculate_check_sum(packet)
        packet.extend(check_sum_byte)
        packet.append(0xff) # Stop byte
        
        return packet

    def _calculate_check_sum(self, packet):
        """Algorithm is: add up all bytes (except start byte). The least significant byte is the check sum. 
        Special cases for 0xfe and 0xff."""
        packet_sum = 0
        for byte in packet[1:]:
            packet_sum = packet_sum + byte
        packet_sum = packet_sum & 0xff
        
        check_sum = bytearray()
        if packet_sum == 0xfe:
            check_sum.append(0xfe)
            check_sum.append(0x00)
        elif packet_sum == 0xff:
            check_sum.append(0xfe)
            check_sum.append(0x01)
        else:
            check_sum.append(packet_sum)
        return check_sum

    def _text_to_mp(self, text):
        """Serializes text object to mobitec protocol.
        Accounts for deviations from ASCII codes."""
        horizontal_offset = text.pos_x
        vertical_offset = text.pos_y + text.font.height  # Compensation for quirky offset
        if text.font.name == "pixel_subcolumns":
            vertical_offset -= 1  # Don't ask me why
        data = self._data_header(text.font.code, horizontal_offset, vertical_offset)
        special_char_mapping = {
            "Å": 0x5d,
            "å": 0x7d,
            "Ä": 0x5b,
            "ä": 0x7b,
            "Ö": 0x5c,
            "ö": 0x7c,
            "!": 0x21
        }
        for char in text.string:
            if char in special_char_mapping:
                char = special_char_mapping[char]
            else:
                char = ord(char)
            data.append(char)
        return data
        
    def _bitmap_to_mp(self, bitmap, pos_x, pos_y):
        """Serializes bitmap to mobitec protocol."""
        data = bytearray()
        mobitec_subcolumn_matrix = bitmap.convert_to_sm()
        for band in range(len(mobitec_subcolumn_matrix)):
            data_header = self._data_header(0x77, pos_x, pos_y + band * 5 + 4)
            data.extend(data_header)
            for subcolumn in range(bitmap.width):
                subcolumn_code = self.addBits(mobitec_subcolumn_matrix[band][subcolumn])
                data.append(subcolumn_code)
        return data

    def addBits(self, bits):
        ret = 32
        for i in range(len(bits)):
            ret += bits[i]*2**i
        return ret

    def _data_header(self, font, horizontal_offset, vertical_offset):
        """Generates mobitec protocol data section header."""
        header = bytearray()
        header.append(0xd2)
        header.append(horizontal_offset)
        header.append(0xd3)
        header.append(vertical_offset)
        header.append(0xd4)
        header.append(font)
        return header

    def _packet_header(self):
        """Generates mobitec protocol packet header."""
        header = bytearray()
        header.append(self.address)
        header.append(0xa2) # Text mode
        header.append(0xd0)
        header.append(self.width)
        header.append(0xd1)
        header.append(self.height)
        return header
        
    def display(self):
        """Sends contents of the buffer to the display and prints sender output."""

        packet = self._create_packet()
        length = len(packet)
        #print("packet length: " + str(length))

        with serial.Serial(self.port, 4800, timeout=1) as ser:
            # Flush input buffer to avoid reading stale messages
            ser.reset_input_buffer()

            # Send header + data
            ser.write(packet + b'\n')

            # Give the sender time to process
            sleep(0.2)
            
            # Read and print all available output from sender
            while ser.in_waiting > 0:
                
                line = ser.readline().decode(errors='replace').strip()
                if line:
                    print("Sender:", line)
            
    def clear_display(self):
        """Clears the display buffer."""
        self.text_buffer = []
        self.image_buffer = []
        # Display to clear (may want to sleep a bit after?)
        self.display()
        
    def set_position(self, x, y):
        """Set the x y position."""
        self.position = {
            "x": x,
            "y": y
        }
        
    def print_image(self, image, pos_x=0, pos_y=0):
        """Adds a bitmap to the image buffer. A full rendered Scene goes at 0, 0."""
        self.image_buffer.append((image, pos_x, pos_y))