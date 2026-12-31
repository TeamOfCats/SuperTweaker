fn main() {
    let args: Vec<String> = std::env::args().collect();
    std::process::exit(supertweaker_core::cli::run(&args));
}
