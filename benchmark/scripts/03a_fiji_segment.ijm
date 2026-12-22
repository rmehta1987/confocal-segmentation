// Step 3a baseline: headless Fiji 3D segmentation of one crop, PC somata and nuclei separately.
// docs/pilot_benchmark_plan.md §4.3 (3a). Writes RAW uint16 label images only; border removal
// and soma-nucleus linking happen in Python (pilotbench.linking) so Fiji, Cellpose and the
// ground truth share one post-processing path. Driven by 03a_run_fiji.py, which reads the crop
// with the same Python reader Cellpose uses and hands Fiji one calibrated uint16 ImageJ stack per
// channel (headless Fiji cannot get an image back from the Bio-Formats Importer). It passes
//   soma_in=<tif>;nuc_in=<tif>;outdir=<dir>;aniso=<dz/dx>;dx=<um>;dz=<um>;
//   s_rb=..;s_sig=..;s_thr=..;s_dyn=..;s_oxy=..;s_oz=..;n_rb=..;n_sig=..;n_thr=..;n_dyn=..;n_oxy=..;n_oz=..
// (s_ = soma, n_ = nucleus; rb = rolling-ball px, sig = Gaussian xy sigma px, thr = auto-threshold
// method, dyn = watershed dynamic, oxy/oz = radius in voxels of an optional 3D ball opening of
// the mask, 0 = off; it removes structures thinner than the ball, such as dendrite fragments). Volume limits are NOT applied here: the same filter runs on
// every method's output in Python (pilotbench.linking.filter_volume).
// Known limitation: the Borgefors (3,4,5) distance transform is isotropic in voxels, while voxels
// are 0.31 x 0.31 x 0.45 µm, so watershed seeds are slightly biased along z.
// Requires MorphoLibJ (IJPB-plugins update site); the shared Fiji module does not have it.

// The macro language has no maps; List is its global key-value store.
List.clear();
parts = split(getArgument(), ";");
for (i = 0; i < parts.length; i++) {
    eq = indexOf(parts[i], "=");
    List.set(substring(parts[i], 0, eq), substring(parts[i], eq + 1));
}
setBatchMode(true);
print("IJ_VERSION " + getVersion());

segment(List.get("soma_in"), "s", List.get("outdir") + "/raw_soma.tif");
segment(List.get("nuc_in"), "n", List.get("outdir") + "/raw_nuc.tif");
print("FIJI_DONE");
// run("Quit") leaves the headless JVM alive (it hung 55 min on the first smoke run); exit hard.
eval("script", "System.exit(0);");

// One channel stack -> one 3D label image; p selects soma ("s") or nucleus ("n") parameters.
function segment(inPath, p, outPath) {
    open(inPath);
    work = getTitle();
    // Rolling ball works plane by plane; radius tied to object size so whole somata are
    // not flattened into background (plan §4.3 table).
    run("Subtract Background...", "rolling=" + List.get(p + "_rb") + " stack");
    sig = parseFloat(List.get(p + "_sig"));
    // z sigma in voxels = xy sigma / anisotropy, so the smoothing is isotropic in µm.
    run("Gaussian Blur 3D...", "x=" + sig + " y=" + sig + " z=" + d2s(sig / parseFloat(List.get("aniso")), 3));
    // Threshold from the whole-stack histogram of the measured uint16 range; no absolute
    // value from the old macros is reused (plan §3, 12-bit row).
    thr = List.get(p + "_thr");
    setAutoThreshold(thr + " dark stack");
    run("Convert to Mask", "method=" + thr + " background=Dark black");
    oxy = parseInt(List.get(p + "_oxy"));
    if (oxy > 0) {
        // MorphoLibJ opens into a new image; the watershed then runs on that image.
        run("Morphological Filters (3D)", "operation=Opening element=Ball x-radius=" + oxy + " y-radius=" + oxy + " z-radius=" + List.get(p + "_oz"));
        print("OPENED " + p + " " + getTitle());
    }
    run("Distance Transform Watershed 3D", "distances=[Borgefors (3,4,5)] output=[16 bits] normalize dynamic=" + List.get(p + "_dyn") + " connectivity=6");
    saveAs("Tiff", outPath);
    close("*");
}
