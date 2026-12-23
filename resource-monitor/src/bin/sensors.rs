//! Started by zorin11-resource-sensors.socket with the connection as standard output.
fn main() {
    // The monitor closing its window ends the stream; that is the normal way out.
    let _ = monitor::helper::stream(std::io::stdout().lock());
}
