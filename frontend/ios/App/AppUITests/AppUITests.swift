import XCTest

/// Drives the app in the simulator, against frontend/e2e/server.py on the same Mac.
final class AppUITests: XCTestCase {
    let app = XCUIApplication()
    var page: XCUIElement { app.webViews.firstMatch }

    override func setUp() {
        continueAfterFailure = false
        app.launch()
        // The keychain outlives a test, so the last one may still be signed in.
        let account = page.links["Account"]
        let ready = NSPredicate { _, _ in account.exists || self.page.links["Create an account"].exists }
        wait(for: [expectation(for: ready, evaluatedWith: nil)], timeout: 120)
        if account.exists {
            account.tap()
            tap(page.buttons["Sign out"])
            tap(page.links["Create an account"])
            tap(page.links["Sheet Music Restorer"])
        }
    }

    override func tearDown() {
        photograph("end of \(name)")
    }

    func testSignUpAndComeBack() {
        find(page.links["Create an account"], "the first screen did not appear")
        photograph("first screen")
        XCTAssertGreaterThanOrEqual(page.links["Sign in"].frame.minY, 44, "the header is under the status bar")
        signUp()

        let tab = page.links["Account"]
        XCTAssertLessThanOrEqual(tab.frame.maxY, app.frame.maxY - 20, "the tabs are under the home bar")
        photograph("signed in")

        app.terminate()
        app.launch()
        find(page.staticTexts["No scores yet"], "the session was lost when the app closed")
        page.links["Account"].tap()
        tap(page.buttons["Sign out"])
        find(page.staticTexts["Sign in"], "signing out did not work")
    }

    func testScanAPhoto() {
        signUp()
        page.links["Scan"].tap()
        find(page.staticTexts["Scan a page"], "the scan page did not open")
        photograph("scan")
        tap(page.staticTexts["Choose a file"])
        tap(app.buttons["Photo Library"])
        let photo = app.images.matching(NSPredicate(format: "label BEGINSWITH 'Photo'")).firstMatch
        find(photo, "the photo library is empty")
        sleep(3) // it cannot be tapped while the library slides in
        let restore = page.buttons["Restore this page"]
        // Some versions of iOS show the photo first and ask to confirm it.
        let confirm = app.buttons.matching(NSPredicate(format: "label IN {'Add', 'Done', 'Choose', 'Select', 'Use Photo'}")).firstMatch
        // The pictures can still move when they load, and then the first tap misses.
        for _ in 1...3 where !restore.exists && photo.exists {
            photo.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
            if !restore.waitForExistence(timeout: 10), confirm.exists {
                photograph("confirming the photo")
                confirm.tap()
                _ = restore.waitForExistence(timeout: 10)
            }
        }
        find(restore, "the photo was not taken over")
        tap(page.staticTexts["Written for"]) // its label, which opens the list
        let keyboard = app.keyboards.firstMatch
        let flute = page.descendants(matching: .any)["Flute"].firstMatch
        find(flute, "the instrument list did not open")
        if keyboard.waitForExistence(timeout: 10) {
            sleep(2) // it slides in
            photograph("instrument list")
            XCTAssertLessThanOrEqual(flute.frame.maxY, keyboard.frame.minY, "the instrument list is behind the keyboard")
        }
        app.typeText("Bb trump")
        photograph("choosing an instrument")
        let trumpet = page.descendants(matching: .any)["B♭ trumpet"].firstMatch
        find(trumpet, "the instrument was not found")
        if keyboard.exists {
            XCTAssertLessThanOrEqual(trumpet.frame.maxY, keyboard.frame.minY, "the instrument list is behind the keyboard")
        }
        trumpet.tap()
        XCTAssertTrue(keyboard.waitForNonExistence(timeout: 20), "the keyboard stayed up after choosing")
        photograph("photo chosen")
        page.buttons["Restore this page"].tap()
        find(page.buttons["Save PDF"], "the score was not finished")
        photograph("finished score")
        let composer = page.textFields["Composer"]
        type("B. Writer", into: composer)
        if keyboard.exists {
            photograph("naming the composer")
            XCTAssertLessThanOrEqual(composer.frame.maxY, keyboard.frame.minY, "the composer is behind the keyboard")
        }
        // Save tapped straight from the field closes it, and must not share the copy without the new name.
        let save = page.buttons["Save PDF"]
        if keyboard.exists, save.frame.maxY <= keyboard.frame.minY {
            save.tap()
            XCTAssertFalse(app.otherElements["ActivityListView"].waitForExistence(timeout: 5), "the copy without the new composer was shared")
        } else {
            composer.typeText("\n")
        }
        XCTAssertTrue(keyboard.waitForNonExistence(timeout: 20), "the keyboard stayed up after naming the composer")
        // The list of bars to check can also name a bar, so playing has to add one.
        let bars = page.staticTexts.matching(NSPredicate(format: "label MATCHES 'Pickup|Bar [0-9]+'"))
        let listed = bars.count
        tap(page.buttons["Play the score"])
        find(bars.element(boundBy: listed), "the score did not play")
        photograph("playing")
        page.buttons["Save PDF"].tap()
        find(app.otherElements["ActivityListView"], "the share sheet did not open")
    }

    func testRecord() {
        // A busy build machine can lose the first tap after launch.
        for _ in 1...3 where !page.buttons["Record"].exists {
            tap(page.links["Transcribe a recording"])
            _ = page.buttons["Record"].waitForExistence(timeout: 20)
        }
        tap(page.buttons["Record"])
        // iOS asks for the app, and then WebKit asks for the page.
        let springboard = XCUIApplication(bundleIdentifier: "com.apple.springboard")
        for alert in [springboard.alerts.firstMatch, app.alerts.firstMatch] where alert.waitForExistence(timeout: 15) {
            alert.buttons["Allow"].tap()
        }
        let stop = page.buttons["Stop and write it out"]
        find(stop, "recording did not start")
        sleep(3)
        photograph("recording")
        for _ in 1...3 where stop.exists {
            stop.tap()
            _ = stop.waitForNonExistence(timeout: 10)
        }
        // What the build machine's microphone picks up varies, so a score and "no notes" are both right.
        let heard = NSPredicate(format: "label BEGINSWITH 'No notes were heard' OR label BEGINSWITH 'Tap a note'")
        find(page.staticTexts.matching(heard).firstMatch, "the recording was not listened to")
    }

    private func signUp() {
        tap(page.links["Create an account"])
        type("player-\(UUID().uuidString.prefix(8).lowercased())@example.com", into: page.textFields["Email"])
        type("Valve-Oil-1902", into: page.secureTextFields["Password"])
        page.secureTextFields["Password"].typeText("\n")
        find(page.staticTexts["No scores yet"], "signing up did not work")
    }

    private func type(_ text: String, into field: XCUIElement) {
        tap(field)
        field.typeText(text)
    }

    private func tap(_ element: XCUIElement) {
        find(element, "missing: \(element)")
        element.tap()
    }

    /// Fails with the words on the screen, which say more than the name of what is missing.
    private func find(_ element: XCUIElement, _ problem: String) {
        if element.waitForExistence(timeout: 60) { return }
        // One snapshot, because looking elements up one by one fails when the screen changes meanwhile.
        let seen = (try? app.snapshot()).map(labels)?.prefix(80).joined(separator: " / ") ?? "unknown"
        XCTFail("\(problem). On the screen: \(seen)")
    }

    private func labels(_ element: XCUIElementSnapshot) -> [String] {
        (element.label.isEmpty ? [] : [element.label]) + element.children.flatMap(labels)
    }

    private func photograph(_ name: String) {
        let picture = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        picture.name = name
        picture.lifetime = .keepAlways
        add(picture)
    }
}
