fn main() {
    use monitor::{sampler::*, store::show};
    let s = start(500, || {});
    s.want_repeats.store(true, std::sync::atomic::Ordering::Relaxed);
    std::thread::sleep(std::time::Duration::from_secs(3));
    let st = lock(&s.store);
    let mut g = String::new();
    for x in &st.series { if x.group != g { g = x.group.clone(); println!("[{g}]"); }
        println!("   {:<38} {:>12}  {}  {:?}", x.name, x.last.map_or("-".into(), |v| show(x.kind, v, false)), x.id, x.limit); }
    let f = lock(&s.facts); println!("{:#?}\n{} {} {:?}", f.gpus, f.computer, f.bios, f.sensors_ready); println!("{:?}\n{:?}\n{:?}\n{:?}", f.volumes, f.links, f.batteries, f.drives); println!("{:?}", f.cpu);
}
