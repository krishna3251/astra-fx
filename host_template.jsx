// Astra FX. Run the generated build.jsx in a NEW EMPTY After Effects project.
(function () {
    var job = __ASTRA_JOB__;
    var folder = new File($.fileName).parent;
    var path = function (name) { return new File(folder.fsName + "/" + name); };
    var info = null, i, nativeEffect, control, test, layer, value, item;
    if (!app.project || app.project.file || app.project.numItems || path("probe.aep").exists) {
        throw new Error("Start with an empty unsaved project and a fresh job.");
    }
    for (i = 0; i < app.effects.length; i++) {
        if (app.effects[i].matchName === job.effect) { info = app.effects[i]; break; }
    }
    if (!info) { throw new Error("Effect missing: " + job.effect); }
    var options = new ImportOptions(path("source/00000.png"));
    options.sequence = true;
    var source = app.project.importFile(options);
    source.mainSource.conformFrameRate = job.fps;
    if (source.width !== job.width || source.height !== job.height ||
        Math.round(source.duration * job.fps) !== job.frames) {
        throw new Error("Sequence timing or size mismatch");
    }
    control = app.project.items.addComp("AstraControl", job.width, job.height, 1,
                                        job.frames / job.fps, job.fps);
    control.displayStartTime = 0;
    control.layers.add(source);
    test = control.duplicate();
    test.name = "AstraEffect";
    layer = test.layer(1);
    nativeEffect = layer.property("ADBE Effect Parade").addProperty(job.effect);
    if (!nativeEffect || nativeEffect.matchName !== job.effect) {
        throw new Error("Effect failed to load");
    }
    nativeEffect.enabled = true;
    for (i = 0; i < job.parameters.length; i++) {
        item = job.parameters[i];
        value = nativeEffect.property(item.property);
        if (!value) { throw new Error("Missing effect control: " + item.property); }
        value.setValue(item.value);
    }
    app.project.save(path("probe.aep"));
    var receipt = path("loaded.txt");
    receipt.encoding = "UTF-8";
    if (!receipt.open("w")) { throw new Error("Cannot write host result"); }
    receipt.writeln(job.id);
    receipt.writeln(job.effect);
    receipt.writeln(info.version);
    receipt.writeln(app.version);
    receipt.close();
}());
