# Save this file as client_gui.py (replaces the old one)
import socket
import threading
import sys
import os
import queue
import tkinter as tk
from tkinter import scrolledtext
from tkinter import simpledialog
from tkinter import messagebox
from tkinter import filedialog  

# --- Configuration ---
HOST = '127.0.0.1'  
PORT = 65432        

# --- Global Variables ---
client_socket = None
message_queue = queue.Queue()
username = ""
# NEW: Event to signal that the server has approved the file transfer
file_go_event = threading.Event() 

def receive_messages(sock, q):
    """
    This function runs in a background thread and listens for messages.
    It now handles newline-terminated messages and a "FILE" state.
    """
    buffer = b""
    state = "TEXT"  # Start in TEXT mode
    file_info = {}  # To store info about the file we are receiving

    while True:
        try:
            # Read data from socket
            data = sock.recv(4096)
            if not data:
                q.put("Connection lost. You have been disconnected from the server.")
                break
            
            buffer += data

            if state == "TEXT":
                # --- We are in TEXT mode ---
                # Process as many newline-terminated messages as we have
                while b'\n' in buffer:
                    message_data, buffer = buffer.split(b'\n', 1)
                    message = message_data.decode('utf-8')

                    if message.startswith('FILE_IN|'):
                        _, sender, filename, filesize = message.split('|')
                        q.put(f"{sender} is sending you a file: {filename} ({filesize} bytes)...")
                        # --- CHANGE STATE TO "FILE" ---
                        state = "FILE" 
                        file_info = {'name': filename, 'size': int(filesize), 'received': 0, 'data': b''}
                    elif message.startswith('FILE_GO|'):
                        file_go_event.set() # Signal the send_file_thread to "GO"
                    elif message.startswith('FILE_END|'):
                        # This is sent *after* the file data
                        q.put(f"File transfer of {message.split('|',1)[1]} is complete.")
                    else:
                        q.put(message) # Regular chat/system message
            
            elif state == "FILE":
                # --- We are in FILE mode ---
                bytes_needed = file_info['size'] - file_info['received']
                
                if len(buffer) >= bytes_needed:
                    # We have enough (or more than) enough data
                    file_chunk = buffer[:bytes_needed]
                    file_info['data'] += file_chunk
                    file_info['received'] += bytes_needed
                    buffer = buffer[bytes_needed:] # Keep the leftover
                    
                    # --- File is complete! ---
                    save_path = f"received_gui_{file_info['name']}"
                    with open(save_path, 'wb') as f:
                        f.write(file_info['data'])
                    
                    q.put(f"File received! Saved as {save_path}.")
                    
                    # --- CHANGE STATE BACK TO "TEXT" ---
                    state = "TEXT"
                    file_info = {}
                    
                    # IMPORTANT: The buffer might now contain text (like FILE_END\n).
                    # The main loop will re-check the buffer in "TEXT" mode.
                
                else:
                    # We don't have enough data yet, just store what we have
                    file_info['data'] += buffer
                    file_info['received'] += len(buffer)
                    buffer = b""
                    # Loop back to recv() for more data

        except UnicodeDecodeError:
            q.put(f"[ERROR] Decoding error. Resetting connection state.")
            buffer = b""
            state = "TEXT"
        except Exception as e:
            q.put(f"Error: Connection lost ({e}). You can close this window.")
            sock.close()
            break


class ChatClientApp:
    def __init__(self, root):
        self.root = root
        root.title(f"Chat Client - {username}")
        root.geometry("550x450") 
        root.configure(bg="#f0f0f0") 

        # --- Widgets (Same as before) ---
        self.chat_frame = tk.Frame(root, bg="#f0f0f0")
        self.chat_scroll = tk.Scrollbar(self.chat_frame)
        self.chat_box = scrolledtext.ScrolledText(self.chat_frame, wrap=tk.WORD, state='disabled',
                                                  font=("Helvetica", 10), bg="#ffffff")
        self.chat_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.chat_box.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.chat_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # --- Tags (Same as before) ---
        self.chat_box.tag_config('system', foreground='#00008B') 
        self.chat_box.tag_config('own_message', foreground='#006400')
        self.chat_box.tag_config('other_message', foreground='#000000')
        self.chat_box.tag_config('file', foreground='#8B008B') 
        self.chat_box.tag_config('error', foreground='#FF0000') 

        # --- Entry Box & Buttons (Same as before) ---
        self.msg_frame = tk.Frame(root, bg="#f0f0f0")
        self.msg_entry = tk.Entry(self.msg_frame, width=40, font=("Helvetica", 10))
        self.send_button = tk.Button(self.msg_frame, text="Send", command=self.send_message, 
                                     bg="#4CAF50", fg="white", relief=tk.FLAT)
        self.file_button = tk.Button(self.msg_frame, text="Attach File", command=self.open_file_dialog,
                                     bg="#008CBA", fg="white", relief=tk.FLAT)
        self.msg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(10, 5), pady=10, ipady=5)
        self.send_button.pack(side=tk.RIGHT, padx=(0, 10), pady=10, ipady=4)
        self.file_button.pack(side=tk.RIGHT, padx=5, pady=10, ipady=4)
        self.msg_frame.pack(fill=tk.X)

        # --- Bindings (Same as before) ---
        self.root.bind('<Return>', self.send_message_event)
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.msg_entry.focus_set()
        self.check_queue()

    def send_message_event(self, event):
        self.send_message()

    def send_message(self):
        message = self.msg_entry.get()
        if not message:
            return
        
        self.msg_entry.delete(0, tk.END)
        
        if message.startswith('/send'):
            self.display_message(f"You: {message}", tag='own_message') 
            file_thread = threading.Thread(target=self.send_file_thread, args=(message,), daemon=True)
            file_thread.start()
        else:
            chat_thread = threading.Thread(target=self.send_chat_message_thread, args=(message,), daemon=True)
            chat_thread.start()

    def send_chat_message_thread(self, message):
        """ UPDATED: Sends a normal chat message with a newline. """
        global client_socket
        try:
            # ADDED b'\n' for message framing
            client_socket.send(f"CHAT|{message}".encode('utf-8') + b'\n')
            message_queue.put(f"You ({username}): {message}")
        except Exception as e:
            message_queue.put(f"Error: Your message could not be sent.")

    def send_file_thread(self, message):
        """
        UPDATED: This function now waits for the 'file_go_event'
        before sending the binary file data.
        """
        global client_socket
        try:
            parts = message.split(' ', 2)
            target_name = parts[1]
            filepath = parts[2].strip() 

            if not os.path.exists(filepath):
                message_queue.put(f"Error: File not found at {filepath}")
                return
            
            filesize = os.path.getsize(filepath)
            filename = os.path.basename(filepath)
            
            # --- NEW SYNCHRONIZATION LOGIC ---
            
            # 1. Clear the event (in case it was set before)
            file_go_event.clear()
            
            # 2. Send the file request (WITH newline)
            client_socket.send(f"FILE|{target_name}|{filename}|{filesize}".encode('utf-8') + b'\n')
            
            message_queue.put(f"Waiting for {target_name} to accept {filename}...")
            
            # 3. Wait for the event to be set by the receiver thread
            #    We'll wait for up to 10 seconds.
            if file_go_event.wait(timeout=10.0):
                # Server sent "GO"!
                message_queue.put(f"Sending {filename}...")
                with open(filepath, 'rb') as f:
                    while True:
                        chunk = f.read(4096)
                        if not chunk:
                            break
                        client_socket.send(chunk) # Send raw binary data
                
                # Note: The server will send FILE_END to the receiver.
                # We don't need to send it.
                message_queue.put(f"Successfully sent {filename}.")
            else:
                # .wait() returned False (timed out)
                message_queue.put(f"Error: {target_name} did not respond (timeout).")

        except IndexError:
            message_queue.put("Error: Invalid /send command. Please use the 'Attach File' button.")
        except Exception as e:
            message_queue.put(f"Error: Failed to send file. ({e})")

    def open_file_dialog(self):
        filepath = filedialog.askopenfilename()
        if not filepath:
            return 

        target_user = simpledialog.askstring("Send File", 
                                             f"Enter username to send '{os.path.basename(filepath)}' to:", 
                                             parent=self.root)
        if not target_user:
            return 
        
        message = f"/send {target_user} {filepath}"
        self.display_message(f"Preparing to send {os.path.basename(filepath)} to {target_user}...", tag='file')
        file_thread = threading.Thread(target=self.send_file_thread, args=(message,), daemon=True)
        file_thread.start()

    def check_queue(self):
        """Check the message queue for new messages and display them."""
        try:
            while not message_queue.empty():
                message = message_queue.get()
                
                # --- Updated logic for new message formats ---
                msg_lower = message.lower()
                
                if message.startswith(f"You ({username})"):
                    self.display_message(message, tag='own_message')
                elif message.startswith('<'):
                    self.display_message(message, tag='other_message')
                elif message.startswith('Error:'):
                    self.display_message(message, tag='error')
                elif 'file' in msg_lower or 'sending' in msg_lower or 'saved' in msg_lower:
                    self.display_message(message, tag='file')
                else:
                    # Catches "Welcome", "Connection lost", "[SYSTEM]", "joined", "left", etc.
                    self.display_message(message, tag='system')
        finally:
            self.root.after(100, self.check_queue) 

    def display_message(self, message, tag=None):
        """Safely inserts a message into the chat box with a color tag."""
        self.chat_box.config(state='normal')
        self.chat_box.insert(tk.END, message + "\n")
        if tag:
            self.chat_box.tag_add(tag, "insert-1c linestart", "insert-1c lineend")
        self.chat_box.config(state='disabled')
        self.chat_box.see(tk.END) 

    def on_closing(self):
        global client_socket
        try:
            client_socket.close()
        except Exception as e:
            print(f"Error closing socket: {e}")
        finally:
            self.root.destroy()
            sys.exit()

def main():
    global client_socket, username
    
    root_tk = tk.Tk()
    root_tk.withdraw() 

    username = simpledialog.askstring("Username", "Please enter your username", parent=root_tk)
    if not username:
        print("Username not provided. Exiting.")
        root_tk.destroy()
        sys.exit()
    
    try:
        client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client_socket.connect((HOST, PORT))
        # Send the *first* message (username) WITHOUT a newline,
        # to match our server's first .recv()
        client_socket.send(username.encode('utf-8'))
    except ConnectionRefusedError:
        messagebox.showerror("Connection Failed", "Could not connect to the server. Is it running?")
        root_tk.destroy()
        sys.exit()
    except Exception as e:
        messagebox.showerror("Error", f"An error occurred: {e}")
        root_tk.destroy()
        sys.exit()

    receiver_thread = threading.Thread(target=receive_messages, args=(client_socket, message_queue), daemon=True)
    receiver_thread.start()

    root_tk.deiconify()
    app = ChatClientApp(root_tk)
    root_tk.mainloop()

if __name__ == "__main__":
    main()